"""Read-only linkage at an explicit cutoff. Only source-independent authority supplies labels."""
import csv
from collections import Counter, defaultdict
from scripts import join_ledger as guarded

ledger=guarded.ledger
JOB_FIELDS=(*ledger.SCOPE,"job_id","kind","issued_at","started_at","finished_at","canceled_at","charged_cents")


def evidence_versions(records,clock):
    """Keep the original first publication and the clock at which its identity became disputed."""
    groups=defaultdict(list)
    for r in records:
        identity=(r["origin"],r["record_id"])
        if r not in groups[identity]:
            groups[identity].append(r)
    first,disputes=[],[]
    for versions in groups.values():
        versions.sort(key=lambda r:ledger.utc(r[clock]))
        first.append(versions[0])
        if len(versions)>1:
            disputed_at=ledger.utc(versions[1][clock])
            disputes.extend((r,max(disputed_at,ledger.utc(r[clock]))) for r in versions)
    return first,disputes


def reconcile(inputs,cutoff,origins):
    at=ledger.utc(cutoff)
    raw_receipts=ledger.read(inputs/"receipts.csv",ledger.RECEIPTS)
    raw_labels=ledger.read(inputs/"independent_ledger.csv",ledger.LEDGER)
    receipts,receipt_disputes=evidence_versions(raw_receipts,"available_at")
    accepted_labels,label_disputes=evidence_versions(raw_labels,"published_at")
    rows,strata,counts,observations,_=guarded.reconcile_inputs(inputs,cutoff,origins,decision_clocks=True,
                                                              evidence_tables=(receipts,accepted_labels))
    counts.update(raw_receipts=len(raw_receipts),raw_ledger_rows=len(raw_labels))
    labels=ledger.indexed(accepted_labels,("budget","approval"))
    with (inputs/"decisions.csv").open(encoding="utf-8-sig",newline="") as stream:
        decision_input={(*ledger.key(r),ledger.utc(r["decided_at"])):r for r in csv.DictReader(stream)}
    evidence=ledger.indexed(receipts,ledger.KINDS)
    channels={r["decision_origin"] for r in decision_input.values()}|{r["origin"] for r in raw_receipts}
    receipt_conflicts=defaultdict(list)
    label_conflicts=defaultdict(list)
    evidence_errors=[]
    for source,group,index in (("receipts",receipt_disputes,receipt_conflicts),
                               ("independent_ledger",label_disputes,label_conflicts)):
        for r,visible in group:
            if visible<=at:
                index[ledger.key(r),r["kind"]].append((r,visible))
                evidence_errors.append(dict(source=source,scope=ledger.key(r),kind=r["kind"],origin=r["origin"],
                                            record_id=r["record_id"],conflict_visible_at=visible.isoformat()))
    job_table=inputs/"jobs.csv"
    jobs=ledger.read(job_table,JOB_FIELDS) if job_table.exists() else []
    validated={}
    errors=[]
    invalid_scopes=set()
    first_invalid={}
    for j in jobs:
        scope=None
        issue=None
        try:
            scope=ledger.key(j)
            key=(*scope,j["job_id"])
            issue=ledger.utc(j["issued_at"])
            if issue>at:
                continue
            if not j["job_id"] or j["kind"] not in ("budget","approval"):
                raise ValueError("invalid job identity")
            start,finish,cancel=(ledger.utc(j[k]) if j[k] else None for k in ("started_at","finished_at","canceled_at"))
            if ((start and start<issue) or (finish and (not start or finish<start)) or
                    (cancel and (start or cancel<issue)) or int(j["charged_cents"])<0):
                raise ValueError("inconsistent job clocks or charge")
            if key in validated and validated[key]!=j:
                if validated[key] is not None:
                    issue=min(issue,ledger.utc(validated[key]["issued_at"]))
                validated[key]=None
                raise ValueError("conflicting physical job")
            validated[key]=j
        except (KeyError,TypeError,ValueError) as error:
            errors.append(dict(job=j.get("job_id"),reason=str(error)))
            if scope is not None:
                invalid_scopes.add(scope)
                if scope not in first_invalid or issue is None:
                    first_invalid[scope]=issue
                elif first_invalid[scope] is not None:
                    first_invalid[scope]=min(first_invalid[scope],issue)
    groups=defaultdict(list)
    for j in validated.values():
        if j and ledger.utc(j["issued_at"])<=at:
            groups[ledger.key(j)].append(j)
    # Audit the dispatch-to-receipt link once per physical receipt. An earlier
    # decision's action flag cannot label a response to a subsequent issue.
    orphan_receipts=set()
    if job_table.exists():
        for (scope,kind),records in evidence.items():
            if kind!="budget_paid" or scope in invalid_scopes:
                continue
            issued=[ledger.utc(j["issued_at"]) for j in groups[scope] if j["kind"]=="budget"]
            for r in records:
                if ledger.utc(r["available_at"])<=at and not any(t<=ledger.utc(r["event_at"]) for t in issued):
                    orphan_receipts.add((r["origin"],r["record_id"]))
        counts["unrequested_budget_paid_receipts"]=len(orphan_receipts)
    for row,obs in zip(rows,observations,strict=True):
        key=ledger.key(row)
        clock=ledger.utc(row["decided_at"])
        row["jobs_capture"]="conflicting" if key in invalid_scopes else "observed" if job_table.exists() else "missing"
        prior=[j for j in groups[key] if ledger.utc(j["issued_at"])<clock]
        prefix_conflict=key in first_invalid and (first_invalid[key] is None or first_invalid[key]<clock)
        row["issued_jobs_at_decision"]=len(prior) if job_table.exists() and not prefix_conflict else None
        row["actual_charged_cents"]=sum(int(j["charged_cents"]) for j in groups[key]) if job_table.exists() else None
        if key in invalid_scopes:
            row["actual_charged_cents"]=None
        for kind in ledger.KINDS:
            row[kind+"_asof"]=obs[kind]
            if job_table.exists() and kind.endswith("_paid"):
                paid_col="paid_status" if kind=="budget_paid" else "approval_paid_status"
                all_records=evidence.get((key,kind),())
                row[paid_col]=ledger.receipt_status(all_records,clock,at)
                if kind=="budget_paid" and any((r["origin"],r["record_id"]) in orphan_receipts for r in all_records):
                    row[paid_col]="unrequested_receipt"
                issued=[ledger.utc(j["issued_at"]) for j in prior if kind==j["kind"]+"_paid"]
                visible=[r for r in all_records if ledger.utc(r["available_at"])<=clock]
                if prefix_conflict:
                    status="dispatch_unknown"
                elif not issued:
                    status="unrequested_receipt" if visible else "not_requested"
                else:
                    matched=[r for r in visible if ledger.utc(r["event_at"])>=min(issued)]
                    status=ledger.receipt_status(matched,clock,clock)
                    if status=="no_receipt":
                        status="not_yet_arrived"
                    if len(matched)!=len(visible):
                        status="unrequested_receipt"
                row[kind+"_asof"]=status
            if kind.endswith("_warning") and obs[kind]=="no_warning":
                col=kind+"_checked_at"
                source=decision_input[(*key,clock)]
                stamp=source.get(col)
                row[kind+"_asof"]=("inspection_unknown" if col not in source else
                                   "no_warning" if stamp and ledger.utc(stamp)<=clock else "not_checked")
            disputed=receipt_conflicts.get((key,kind),())
            if disputed:
                status_col={"budget_paid":"paid_status","budget_warning":"warning_status"}.get(kind,kind+"_status")
                row[status_col]="conflicting"
                if any(visible<=clock for _,visible in disputed):
                    row[kind+"_asof"]="conflicting"
        for kind in ("budget","approval"):
            if any(x["origin"] in origins[kind] and x["origin"] not in channels and x["verification"]=="verified"
                   and ledger.utc(x["effective_from"])<=clock and
                   (not x["effective_until"] or clock<ledger.utc(x["effective_until"]))
                   for x,_ in label_conflicts.get((key,kind),())):
                row[kind+"_truth"],row[kind+"_link"]="","conflicting"
            if row[kind+"_link"]=="unlinked" and any(x["origin"] in origins[kind] and x["origin"] not in channels and x["verification"]=="verified"
                    and ledger.utc(x["effective_from"])<=clock and
                    (not x["effective_until"] or clock<ledger.utc(x["effective_until"])) and ledger.utc(x["published_at"])>at
                    for x in labels.get((key,kind),())):
                row[kind+"_link"]="immature"
        row["jobs"]=[{**j,**{k:(j[k] if j[k] and ledger.utc(j[k])<=at else None)
                             for k in ("started_at","finished_at","canceled_at")}} for j in groups[key]]
    n=len(rows)
    if job_table.exists() or evidence_errors:
        by_stratum=defaultdict(list)
        for r in rows:
            by_stratum[tuple(r[k] for k in ledger.GROUP)].append(r)
        strata=[dict(zip(ledger.GROUP,["ALL"]*len(ledger.GROUP)),**ledger.aggregate(rows))]
        strata.extend(dict(zip(ledger.GROUP,k),**ledger.aggregate(v)) for k,v in sorted(by_stratum.items()))
    counts["full_truth_pairs"]=sum(r["budget_link"]==r["approval_link"]=="linked" for r in rows)
    counts["warning_status_counts"]=dict(Counter(r["warning_status"] for r in rows))
    late=Counter(row["budget_link"] for row in rows)
    physical=[j for group in groups.values() for j in group]
    return dict(rows=rows,strata=strata,counts=dict(counts,original_requests=len({ledger.key(r) for r in rows}),
                 physical_jobs=len(physical) if job_table.exists() else None,
                 actual_charged_cents=sum(int(j["charged_cents"]) for j in physical) if job_table.exists() and not errors else None,
                 linkage_rate=counts["full_truth_pairs"]/n if n else None,
                 budget_link_states=late,unidentified=n-counts["full_truth_pairs"],
                 timely_budget_receipt_rate=sum(r["budget_paid_asof"] in ("negative","clear") for r in rows)/n if n else None,
                 quarantined_jobs=len(errors),disputed_evidence_identities=len({(r["source"],r["origin"],r["record_id"])
                     for r in evidence_errors})),quarantine=errors+evidence_errors)

