"""Synthetic boundary cases; these fixtures are never mixed with the operations output."""
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'ledger'))
from join import reconcile,utc
T='2026-11-26T12:00:00Z'
BEFORE='2026-11-26T11:59:00Z'
AFTER='2026-11-26T12:01:00Z'
CLOSE='2026-11-26T13:00:00Z'
def decision(id='r',**options):
    return dict(dict(request_id=id,tenant='tenant',campaign='campaign',operation='change',version='3',
                     decided_at=T,busy='0',eligible='1',paid_budget_requested='0',decision_origin='workflow',
                     capture_probability='1'),**options)
def evidence(d,kind,**changes):
    scope={k:d[k] for k in ('request_id','tenant','campaign','operation','version')}
    if kind in ('budget','approval'):
        base=dict(kind=kind,value='0',effective_from=BEFORE,effective_until=AFTER,published_at=AFTER,
                verification='verified',origin=kind+'-ledger',record_id='balance-'+kind+d['request_id'])
    else:
        base=dict(kind=kind,value='0',event_at=BEFORE,available_at=T,scope_verified='1',
                origin='provider',record_id='receipt-'+kind+d['request_id'])
    return dict(scope|base,**changes)
def reconcile_fixture(d,r,l):
    return reconcile(d,r,l,cutoff=utc(CLOSE),allowed={'budget':['budget-ledger','workflow','provider'],
                    'approval':['approval-ledger']})
class JoinTests(unittest.TestCase):
    def test_empty(self):
        rows,summary,counts=reconcile_fixture([],[],[])
        self.assertEqual((rows,counts['full_truth_pairs'],summary[0]['shortage_upper']),([],0,''))
    def test_nonbusy_unqueried_unanswered_with_independent_shortage(self):
        d=decision();rows,group,info=reconcile_fixture([d],[],[evidence(d,'budget'),evidence(d,'approval')])
        self.assertEqual((rows[0]['busy'],rows[0]['warning_status'],rows[0]['paid_status'],info['full_truth_pairs']),('0','no_receipt','no_receipt',1))
        self.assertEqual([group[0][v] for v in ['shortage_lower','shortage_upper']],[1,1])
    def test_wrong_scope_or_version(self):
        d=decision();rows,_,info=reconcile_fixture([d],[],[evidence(d,'budget',version='4'),evidence(d,'approval',tenant='foreign')])
        self.assertEqual((rows[0]['budget_truth'],rows[0]['approval_truth'],info['unmatched_ledger_scopes']),('','',2))
    def test_postdecision_publication_and_half_open_time(self):
        d=decision();rows,_,_=reconcile_fixture([d],[evidence(d,'budget_warning',available_at=AFTER)],
            [evidence(d,'budget',effective_until=T),evidence(d,'approval',effective_from=T)])
        self.assertEqual((rows[0]['warning_status'],rows[0]['budget_truth'],rows[0]['approval_truth']),('late_only','','0'))
    def test_conflicts_excluded_and_duplicate_idempotence(self):
        d=decision();b=evidence(d,'budget')
        rows,_,_=reconcile_fixture([d],[evidence(d,'budget_warning'),evidence(d,'budget_warning',value='1',record_id='another')],
                [b,b.copy(),evidence(d,'budget',value='1',record_id='conflict')])
        self.assertEqual((rows[0]['warning_status'],rows[0]['budget_link'],rows[0]['budget_truth']),('conflicting','conflicting',''))
    def test_same_source_or_unverified(self):
        d=decision();r=evidence(d,'budget_warning')
        rows,_,_=reconcile_fixture([d],[r],[evidence(d,'budget',origin='provider'),evidence(d,'approval',verification='pending')])
        self.assertEqual((rows[0]['budget_link'],rows[0]['approval_link']),('unlinked','unlinked'))
    def test_bounds_respect_weights(self):
        a=decision();b=decision('uncovered',busy='1',capture_probability='.5')
        _,g,_=reconcile_fixture([a,b],[],[evidence(a,'budget')])
        self.assertAlmostEqual(g[0]['shortage_lower'],1/3)
        self.assertEqual((g[0]['shortage_upper'],g[0]['linked_only_shortage'],len(g)),(1,1,3))
    def test_late_authority_excluded_and_out_of_order_rejected(self):
        d=decision();rows,_,_=reconcile_fixture([d],[],[evidence(d,'budget',published_at='2026-11-27T00:00:00Z')])
        self.assertEqual(rows[0]['budget_truth'],'')
        with self.assertRaises(ValueError):reconcile_fixture([d],[evidence(d,'budget_warning',available_at=BEFORE,event_at=T)],[])
    def test_duplicate_decision_and_conflicting_id_rejected(self):
        d=decision()
        with self.assertRaises(ValueError):reconcile_fixture([d,d.copy()],[],[])
        with self.assertRaises(ValueError):reconcile_fixture([d],[evidence(d,'budget_paid'),evidence(d,'budget_paid',value='1')],[])
    def test_future_receipt_stays_unseen_at_export(self):
        d=decision();rows,_,_=reconcile_fixture([d],[evidence(d,'budget_paid',available_at='2026-11-27T00:00:00Z')],[])
        self.assertEqual(rows[0]['paid_status'],'no_receipt')
    def test_missing_capture_frame_and_timezone(self):
        with self.assertRaises(ValueError):reconcile_fixture([decision(capture_probability='0')],[],[])
        with self.assertRaises(ValueError):reconcile_fixture([decision(decided_at='2026-11-26T12:00:00')],[],[])
if __name__=='__main__':unittest.main()
