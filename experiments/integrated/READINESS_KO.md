# G4 실험 전 구현 및 검증 · 2026-11-28

**READY_FOR_EXPERIMENT**는 아래 고정 입력 회귀, 정적 검사, 임시 네이티브 빌드와 무실행 계획을 통과했다는 뜻이다. 정책의 성능·채택, F08 승급, 운영 효과는 미측정이다. 이번 작업에서 세계 생성, 모델 적합, 파일럿, 성능 비교, 독립 확인은 각각 0회다. 확인 분할에서는 예약 정수만 검사했다.

기준 설계 전문 SHA-256은 `177b0778735dc49a010fd5970802703904d26e03f128bdeaf758d42301394ba4`다. 원본 F08 프로토콜 SHA-256은 `eb2a293772b85bde7034979f7827f668dc544952819286302ab12a4cb5427352`, 실행기는 `12ed724d08f2559211f1341c1043e4732b4729e895c2471ed7b2e3a946bae127`이다. 계획이 반환하는 시드 배정표 해시는 `52ad8aa1c117556f068e79878e8e768619d6291394bb6ec6d9ebbb295db38da8`다.

## 요구사항 대응표

경로는 저장소 기준이다. 아래의 짧은 모듈명은 `experiments/integrated/`, `test_` 심볼은 `tests/test_integrated_fixed.py`를 기준으로 한다. ‘고정’은 손으로 지정한 입력 또는 보관된 사례에서 확인한 동작이고 ‘빌드·계획’은 실제 실행기의 연결 상태다.

| 설계 | 소스·심볼 | 실제 진입점 또는 구성 | 검증 및 범위 |
|---|---|---|---|
| §1·2·10 연구 순서, 기존 근거, 전이 범위 | `design.STAGES`, `CONTROLS`, `policy.recommendations`, `analysis.interaction`, `models.fifo_probability`, `branches.opportunities` | 원본 F08 우선, P×범위, 기전·잔차·직접 비교, 이웃비용, 감사 배분 | 고정 `test_original_fixture_saved_evidence`, `test_pair_identity_loss_and_interaction`, 계획 `all`. 과거 라우팅·감사·동시쌍 수치는 `load-routing/protocol.json`, `baseline/reports/`, `experiments/NEXT.md`의 역사적 맥락이다. 타 분야 수치를 효과 추정에 사용하지 않는다. |
| §3 4분, 신규 조회 기한, 닫힘과 공개 순서, 32/48센트, 원 분모 | `contracts.legal`, `accepted`, `check_public`, `engine.Simulation.context/apply/finish`, `analysis.pool_table` | 전 자연 흐름, `aggregate` | 고정 `test_first_signed_receipt_at_deadline_and_closure`, `test_worker_start_cancel_deadline_and_fees`, `test_public_prefix_and_nested_clocks` |
| §3·4 G4-F01~F08 재사용, G4-F09 전체 후보 순서·확률, G4-F10 성숙 손실과 물리 발행, G4-F11 중첩 공개 상태 | `scripts/join_ledger.py`, `experiments/checked_ope.py`의 `checked_episodes/verify_accounting`, `experiments/trace_queue.py`의 `validate_decision/prefix_weights`, `experiments/queue_trace.hpp`, `validation.audit_rows/expected_law`, `analysis.audit_costs` | 단일 요청 OPE의 `--allow-policy-version`, `--target`, `--report`. 자연 풀 효과는 `run`의 짝비교 | 고정 `test_f09_full_vector_and_f10_loss`, `test_f09_nonchosen_candidate_from_registered_policy`, `test_charge_quarantine_retains_planned_ids`, `test_f11_shared_nested_before_callback`, 기존 OPE·원장 테스트. 행동·보호감사·추가감사·포함 확률을 따로 기록한다. |
| §4·5.1 최초 개입 요청·모든 결정·권고 결측·표식 밖 오류 | `policy.recommendations/mark_reasons`, `branches.targets/opportunities`, `workflow.record_arm` | `develop`, `labels.jsonl`, `opportunities.json`, `decisions.jsonl` | 고정 `test_r_new_signature_and_empty_opportunities`, `test_s0_subset_and_fixed_policy`. 미표식 표본은 포함 확률과 역확률 가중치를 보존한다. |
| §3·5.1 여섯 동결 정책, 공개 저부하, P0~P4, R | `policy.frozen/marks/intervene/redecide`, `engine.Simulation.tick/context`, `workflow.candidate_arms/check_oracle` | `policy`, `response`; R 대조에서는 취소 꺼짐. P3·P4는 `tune/artifact.json`의 동일 모델을 쓴다. | 고정 `test_only_public_inputs_and_no_duplicate_execution`, `test_s0_subset_and_fixed_policy`, `test_r_only_other_valid_paid_receipt`, `test_models_from_hand_coefficients_and_risk`. 미래 풀의 대조 동등성은 실행 중 결정별로 검사한다. |
| §5.2·9 한 행동 분기, 동일 후속 정책, 증거를 가린 다음 행동, 기전·직접·잔차 | `branches.label_branches/mask_choice/observed_calibration`, `models.features/fifo_probability/estimate/ScoreModel`, `engine.Simulation.clone` | `develop → fit → calibrate`, 개발 S1과 확률 표본, 시간·FIFO·직접·잔차 네 모형의 풀 단위 4폴드, L2 0.1·1·10 | 고정 `test_models_from_hand_coefficients_and_risk`, `test_evidence_mask_preserves_other_receipts_and_wake`, `test_pool_folds_streams_and_independent_workers`, 임시 빌드. 개발 분기는 대상·이웃·전체의 경제 라벨을 남기며 보정은 실제 선택 행동을 관측한다. |
| §5.3·9 위험 식별 범위·계층별 위험·지지·불확실성·제약형 후보 | `audits.bounds`, `ScoreModel.risk_edges/gains/choose`, `models.calibrate/variant/restore`, `workflow.summarize` | `fit`, `calibrate`, `tune`; 4풀·50개 요청, 가중치 6조합, 점추정/풀 재표집 하한 | 고정 `test_models_from_hand_coefficients_and_risk`, `test_q4_signed_neighbor_cost_once`. 계수·스코어·무지지 복귀·해시 재로딩을 확인했다. 적시성 네 군의 전체 풀 비교는 `timing`, 가중치 여섯 쌍과 두 임계값의 비교는 `tune`에 등록했다. |
| §6 Q0~Q4, FIFO·취소 보호·발행 생략·이웃비용 | `native.cpp`, `native.generate`, `engine.Queue`, `policy.lower_finish/intervene`, `ScoreModel.with_neighbors`, `analysis.decomposition/gross` | 원본 F08, `queue`, `combine`; 직전 Q, 동일 정책 off, no_omit, no_neighbor | 고정 `test_original_fixture_saved_evidence`, `test_worker_start_cancel_deadline_and_fees`, `test_q2_equal_vs_strict_and_actual_incident`, `test_q4_signed_neighbor_cost_once`. 시작 우선, 마감 등호, 무환불·양방향 이웃 변화. `f08_result`가 원본 24풀의 쌍·승급 근거를 재검산한다. |
| §7 감사 배분·후속 사용·동시쌍·자연 분모 | `audits.Allocation/History/fixed_list/natural_pairs`, `workflow.run_matched`, 기존 `src/matched.cpp` | `audit`, `matched`; 24개 기회, 자연 도착 적립, 갱신 on/off, uniform/memory48/signed_guard | 고정 `test_audit_allocation_and_physical_issue`, `test_original_fixture_saved_evidence`, 동시쌍 실행기 빌드. 보호·추가·일반 조회 중복, 불완전 블록, 배경 손실과 자연 짝의 희소성을 따로 집계한다. |
| §7 운영 자료 | `operations.reconcile`, `scripts/join_ledger.reconcile_inputs`, 기존 `ledger/join.py` | `operations`; `decisions.csv`, `receipts.csv`, `independent_ledger.csv`, 선택적 `jobs.csv` | 고정 `test_zero_operational_denominator`, `test_operational_scope_cutoff_and_physical_billing`, 원장 테스트. 원 결정을 포함하고 버전·유효구간·공개시각·청구·미성숙·충돌을 보존한다. |
| §8 배정·분할·스트레스·짝짓기 | `design.BASE/STREAMS/ENVIRONMENTS/check_ranges`, `native.generate`, `workflow.run_world` | `plan all`, `stress`; 기본 4조건, 추가 22조건, 확인 3조건. 동일 세계에서 군마다 독립 큐 | 고정 `test_plan_is_pure_and_seed_collisions`, `test_pool_folds_streams_and_independent_workers`. 확인은 조건당 79~192풀 범위만 예약했다. |
| §8·9 짝차·판정·교호작용·표본수·동결 | `analysis.endpoints/interaction/interval/resample/judge/select/size_for`, `workflow.ablations/summarize/execute` | `policy`, `response`, `combine`, `freeze`, `confirm`. 후보 탈락 시 `closest`와 실패 기준을 보존하고 확인 생성을 중단한다. | 고정 `test_gate_equality_power_cap_and_ties`, `test_pair_identity_loss_and_interaction`. 수기 풀 표로 등호·부호·재시도·상한 제한을 확인했다. |
| §9 산출물과 불완전 실행 | `storage.provenance/attempt/validate/check_completed`, `workflow.record_arm/existing_artifact`, `validation.aggregate`, `isolation.guard` | `run STAGE --root ...`, `aggregate ATTEMPT ARM`, `plan STAGE` | 고정 `test_retry_and_pool_accounting_without_store`, `test_charge_quarantine_retains_planned_ids`, `test_plan_is_pure_and_seed_collisions`. 동일 입력의 성공한 풀만 재사용하고 실패 시도·누락·분모를 유지한다. |

## 재검수에서 보완한 결함

아래 ID는 이번 검수의 변경 단위다. 앞 절의 F01~F11은 기존 기록 계약의 식별자다. 회귀 열의 이름은 통합 고정 테스트의 함수 이름에서 `test_`를 뺀 것이다.

| ID · 심각도 | 설계 · 파일과 심볼 | 발생 조건 | 적용한 수정 | 고정 입력 회귀 |
|---|---|---|---|---|
| G4-F12 · 높음 | §5·8·9 `design.STAGES`, `workflow.nomination/candidate_arms/planned_tasks` | 개발에서 고른 구성 요소를 같은 선별 풀에서 다시 평가하거나, 결합 선별에서 모두 탈락한 뒤 기본 정책으로 진행하는 경우 | 구성 요소 후보는 전용 후보 비교 분할에서 제안하고, 결합은 독립 선별에서 결정한다. 후보 비교 분할의 최근접 후보·탈락 이유를 보존한다. 선별 통과 후보가 있어야 스트레스·동결·확인으로 진입한다. 확인 풀 수는 정수 79~192만 허용한다. | `timing_families_outer_folds_and_nomination`, `registered_components_and_freeze_dependencies`, `native_inventory_and_confirmation_range` |
| G4-F13 · 높음 | §5.2·9 `models.split_fold/timing_fold/estimate/calibrate`, `workflow.summarize` | 적시성 예측 오차가 낮아도 실제 P4의 U·W·손실은 나빠질 수 있고, 하위 예측기의 학습 풀이 바깥 검증 폴드와 겹칠 수 있음 | 바깥 검증 풀을 제외하고 안쪽 폴드에서 행동값 학습용 적시 확률을 계산한다. 보정 풀에서 네 모형을 같은 P4로 비교한 뒤 한 계열의 가중치·임계값을 대조한다. 행동값 보정 오차에는 동일 동결 후속 정책의 실현 행을 쓴다. | `timing_families_outer_folds_and_nomination`, `models_from_hand_coefficients_and_risk`. 계수 적합과 모형 선택은 미실행 |
| G4-F14 · 높음 | §3·5 `contracts.check_public`, `engine.Simulation.context`, `branches.mask_choice/label_branches` | 서명이 다음 결정 전에 만료되거나, 먼저 요청한 조회가 다른 조회를 기다리는 동안 도착하고 즉시 행동을 앞당기지 못하는 경우 | 공개 순번과 현재 효력으로 사실을 다시 구성한다. R은 재결정과 서명 수신을 따로 처리한다. 개발 분기에서 해당 응답만 가리고 다른 서명과 직전 발행 상태를 보존한다. | `expired_signatures_and_schema_versions`, `r_keeps_signed_evidence_after_early_decision`, `evidence_mask_preserves_other_receipts_and_wake` |
| G4-F15 · 높음 | §3·4·7 `policy.Choice.cases`, `engine.Simulation.frozen_draw`, `branches.calibration_propensity`, `validation.audit_rows/audit_dispatches` | 같은 요청이 두 번째 무응답 기회에 진입하거나, 유료 결정과 물리 발행의 시각·감사 귀속이 불일치해도 총액은 일치하는 경우 | 기존 보호 추첨 사용 여부를 공개 상태에 기록한다. 비보호 보정행은 보호 질량을 제외한 행동 확률을 사용한다. 결정 이력의 연속성과 실제 발행의 요청·시각·종류·귀속을 센트 합계와 독립적으로 검증한다. | `repeat_protected_lottery_and_dispatch_clock`, `discontinuous_policy_prefix_and_ope`, `charge_quarantine_retains_planned_ids` |
| G4-F16 · 높음 | §6 `models.paired_neighbor_costs/ScoreModel.with_neighbors`, `policy.pick`, `analysis.contrast_targets/attributed_changes` | 짝이 없는 이웃 손실로 조회를 바꾸거나, 고정 P 정책에서 Q4가 빠지거나, 두 군에 공통인 취소를 Q3 생략의 직접 효과로 세는 경우 | 같은 분기 요청의 행동쌍으로 풀별 이웃 차이를 구성한다. 4풀·50요청 및 한쪽 90% 하한에서 이웃 항을 더한 순이득을 확인한다. 불충분하면 직전 행동으로 복귀한다. Q 단계별 개입 요청을 구분하고 전체 손실과 대상·이웃 손실의 합을 대조한다. | `q4_signed_neighbor_cost_once`, `gross_attribution_and_paired_strata` |
| G4-F17 · 높음 | §6·8·9 `native.read_export/read_oracle`, `workflow.verify_f08_pairs/check_matched_rows/existing_artifact`, `storage.validate` | 잘린 원 요청이나 동결 경로, 짝비교 표와 원래 풀 합계의 불일치, 불완전한 재시도 영수증이 후속 입력이 되는 경우 | 등록 N·동결 군·종결 행동을 검사한다. F08의 비용·워커분·U·W를 원래 off/on 합계에서 재계산한다. 동시쌍의 환경·분모·요금·손실과 성공 시도의 원래 풀 키·파일 목록·선행 해시를 검사한다. | `native_inventory_and_confirmation_range`, `f08_rebuild_pair_from_saved_arms`, `retry_and_pool_accounting_without_store` |
| G4-F18 · 높음 | §3·7 `operations.evidence_versions/reconcile`, `scripts/join_ledger.reconcile_inputs` | 한 요청의 뒤 결정에서 발행한 조회가 앞 결정의 미발행 오류로 잡히거나, 같은 증거 ID의 상충 기록이 전체 조인을 중단하는 경우 | 물리 발행과 영수증을 각 결정 시각에 연결한다. 청구는 물리 작업당 한 번 센다. 충돌이 알려진 시각과 권위 원장 유효구간을 보존하고 충돌·미성숙·결측을 원 결정 분모에 남긴다. | `operational_later_issue_and_slow_response`, `conflicting_source_identity_retains_earlier_prefix`, `zero_operational_denominator` |
| G4-F19 · 보통 | §7 `audits.realized_allocation/audit_flow`, `engine.Simulation.ordinary_proposal`, `workflow.run_world` | 보정 예산의 기준 정책이 실제 감사군과 다르거나, 같은 요청·단계가 다른 분에 발생해 고정 목록의 토큰을 쓰는 경우 | 적격 빈도는 동결 adaptive에서 보정한다. 고정 목록에 시각을 포함하고 목록 밖·미도달·잔여 토큰을 보고한다. 보호·추가·중복별 배정, 서명, 공개 및 갱신을 구분하고 일반 조회와 겹친 요금도 한 물리 발행으로 기록한다. | `fixed_audit_unrealized_opportunity`, `audit_allocation_and_physical_issue` |
| G4-F20 · 보통 | §4·8·9 `experiments/trace_queue.prefix_weights`, `analysis.request_strata/component_contrasts/size_for`, `workflow.summarize` | 단일 요청 OPE에 다른 요청이 이어지거나, 후보 확대·보정의 직접 짝차와 정상·선택적 완료 구간이 별도 산출되지 않는 경우 | OPE에서 단위·시각·종결을 확인한다. 마감과 최초 관측 양상의 분모, P·R·Q 단계의 풀 짝차, 스트레스 기준 환경 대조, 정상·선택적 U 구간을 산출한다. 표본 상한을 넘는 필요 풀 수도 t 임계값으로 재검산한다. | `discontinuous_policy_prefix_and_ope`, `gross_attribution_and_paired_strata`, `gate_equality_power_cap_and_ties` |

**구현 시 정한 비교 순서.** 적시성 네 계열의 비교는 0 가중치·점추정 P4로 고정했다. 그 뒤 한 계열에서만 여섯 가중치와 두 불확실성 기준을 비교한다. Q4의 안정성 기준은 같은 요청의 짝을 갖춘 풀 평균의 한쪽 90% t 하한이다. 후보 비교 분할의 최근접 후보는 결합 시험에 제안할 수 있다. 독립 선별에서 통과 후보가 없으면 확인 표본 수와 후보는 미정으로 남는다.

**해석 범위.** 단일 요청 분기의 대상·이웃 차이는 같은 후속 정책으로 추적한다. 여러 요청에 동시 적용한 풀에서 대상·이웃 열은 각 개입에 노출된 요청 집합별 손익이다. 기준 비용과 비교할 수 있는 단위는 U·W의 %p, 요청당 모형 손실·요금, 1,000건당 워커분이다. Q4의 경제성, 위험 예측의 정확도, R의 실제 기회 수, 운영 연결률은 자료가 있어야 추정할 수 있다.

## 2026-11-28 추가 수정과 판정

| ID · 판정 | 수정 전 반례 | 코드와 실행 진입점 | 수정 후 회귀 근거 |
|---|---|---|---|
| G4-F21 · 통과 | 기본 Python 3.12.14에 NumPy·SciPy·pandas가 없었고 기존 수치 검사는 3.11.9에서 실행 | `scripts/g4-python`, `runtime.check`, `run preflight`, `storage.provenance` | 전용 Python에서 세 패키지의 설치·import 버전을 대조했다. 올바른 가상환경 prefix를 유지한 채 실행 파일 경로만 바꾼 반례도 진입 전에 거부한다. 누락·잘못된 버전·import 오류는 패키지명과 복구 명령을 남기며 출력 경로를 만들기 전에 종료한다. `test_runtime_check_and_pre_output_rejection`, `test_runtime_rejects_unregistered_executable_in_valid_prefix` |
| G4-F22 · 통과 | 같은 execute 로그로 U=1·0센트와 defer·U=0·600센트가 기존 결정·발행·비용 검사를 모두 통과 | `validation.audit_terminals/arm_report`, `workflow.record_arm`, `validation.aggregate/raw` | 원 요청·풀·정책, 마지막 시각·슬롯·행동을 연결한다. F와 물리 발행료로 U·W·보류·손실을 재계산한다. 정상 execute/defer는 통과하고 600센트 모순, 누락·중복 종결, 종결 이후 행, 시각·슬롯 불일치는 원 분모에 사유를 남긴다. 재집계는 두 군의 원 분모·분할·조건·풀·시드가 검증된 풀 영수증과 일치해야 진행한다. 저장 직전 거부는 `test_record_arm_retains_terminal_failure_before_pool_totals`에서, 정상·오류 행은 `test_terminal_outcome_join_and_quarantine`, `test_readonly_reaggregation_checks_terminal_before_accepting_totals`에서 확인했다. |
| G4-F23 · 통과 | 스트레스군과 기준군이 같은 변경 도착열을 받아 일정 자체의 효과를 비교할 수 없었음 | `design.ARRIVAL_REFERENCES`, `native.tape_keys/with_arrivals`, `workflow.prepare_arrival_reference/run_world`, `analysis.arrival_contrast`, `stress` | 동일 도착의 서비스 대조를 보존하고 별도의 일정 대조를 추가했다. 워커 1개·서비스 2분·요청 2건에서 둘째 대기는 일정 (0,3)에서 0분, (0,0)에서 2분이다. 같은 일정에서 600센트 차이를 허용하던 재집계를 보완했다. 서로 다른 일정에서 실제 짝차이가 0인 경우는 유효하다. ID·정책·서비스 설정 불일치도 거부한다. `test_arrival_only_paired_fifo`, `test_identical_arrival_schedule_requires_identical_endpoints` |
| G4-F24 · 통과 | 첫 토큰 소비 후 둘째의 조건부 확률 0을 추첨 전 포함확률 0으로도 기록할 수 있었고, 자연 흐름에 실현 경로 기반 수치가 남았음 | `audits.Allocation.offer/fixed_list/population_weight/sampling_summary`, `engine.Simulation.apply`, `validation.validate_audit_law/aggregate`, `audit` | 외생적 24기회 목록에서 첫 추첨 결과에 따라 둘째 조건부 값은 0 또는 1/23이고, 두 경우 모두 둘째 포함확률은 1/24다. 완성 블록 합 1과 미완성 블록의 잔액을 검증했다. 자연 흐름과 구형 결정 로그의 주변 포함확률은 null과 사유를 기록하며 역확률 추정에서 제외한다. 균등·차등 목록의 점수와 추첨값으로 배정과 잔액을 재구성한다. 동일 기회를 두 번 가중해 24가 48이 되던 입력과 왜곡된 포함확률을 거부한다. 과거 차등 목록의 점수를 복원할 수 없으면 가중 결과는 null이다. 보호 1/6 및 32센트 한 물리 호출 회귀도 통과했다. `test_fixed_and_natural_audit_marginals`, `test_fixed_audit_unrealized_opportunity`, `test_fixed_audit_reconciles_registered_list_and_duplicate_observations` |
| G4-F25 · 통과 | develop과 policy·response·queue는 각각 64/64풀이 같았음 | `design.BASE/STAGES/require_model_rows`, `workflow.pool_key/check_lineage`, `plan`, `run`, 성공·재시도 영수증 | 새 candidate 기준 시드는 1140000000이다. 세 단계는 같은 4조건 × 16풀을 쓰는 짝지어진 탐색 비교다. 각 단계와 학습의 중복은 0/64이고 다른 분할의 모든 명명 스트림·F08 예약과 중복도 0이다. 후보 실행기는 범위 밖 조건과 17번째 풀을 세계 생성 전에 거부한다. 재시도와 재집계에서 구 분할과 다른 스트림의 영수증을 거부하며 fit·보정은 입력 시드까지 대조한다. `test_candidate_reservation_model_boundary_and_retries`, `test_candidate_pool_keys_reject_unregistered_tasks_and_old_receipts` |

도착 대조의 정상 일정은 rate_7/8/9 및 short_bursts에서 분당 5.5건이다. 버스트는 4분씩 분당 9.9건과 1.1건을 교대한다. 120분 교대 두 조건은 분당 5.5·10.5건을 평균 8건의 정상 일정과 비교한다. 경보 가용률은 각 쌍에서 균일 0.80/0.80 또는 선택적 0.60/0.95로 동일하다. 참값·서비스 잠재치·요청 ID의 공통 해시와 두 일정 해시를 별도로 기록한다. `stress_pair.json`은 동일 도착 서비스 대조이고 `arrival_pair.json`은 변경 일정과 정상 일정의 짝차다. 분모 N과 원 계수, U·W의 %p, 요청당 요금·모형 손실, 1,000건당 워커분을 기록한다.

결정 스키마 `integrated-v3`의 `audit_sampling.conditional`은 앞선 추첨 이력과 비보호 조건에서의 추가 선택확률이다. `audit_sampling.inclusion`은 명시한 고정 적격 목록의 추첨 전 포함확률이다. 자연 흐름에서는 적격성과 예산이 이전 개입에 의존한다. 고정 목록 전체의 실제 도달을 확인할 수 없는 경우에도 모집단 가중 집계를 제공하지 않는다. 행동 확률, 보호 확률, 결정 로그 표본확률은 기존의 별도 열을 쓴다.

## 검증과 한계

기존 57개에 대응하는 검사, 첫 수정의 회귀 6개, 재검수에서 추가한 회귀 5개까지 총 68개가 통과했다. 통합 47개, OPE 2개, 원장 연결 8개, 동결 원장 11개다. 실패 0개, 건너뜀 0개다. 두 CLI 프로세스가 반환한 14단계 계획의 SHA-256은 모두 `d929db12824e6a6cfac0617fdbd7e4ae0939a6b8affc523ca48f3d68de3cfeda`다. 전후 `runs/` 자체와 하위 19개 경로의 이름·크기·나노초 단위 수정 시각이 일치했다. 두 목록의 SHA-256은 `779548fa496fca6b1a43feb5fff072112c92548cf3269fb4a416bd4ea83a78c4`다. 임시 디렉터리에서 export·matched를 빌드하고 natural·matched 관측기의 C++ 구문을 검사했다.

수정 전 소스 22개 결합 해시는 `6fd627d89146b2112e57ac3dff88050d2b619023a4fb9edf5b9d2cc58cb6e39d`였다. 재검수 시작 시 소스 24개의 해시는 `57f4c56e759b0cb289ef3b024ad49aeb6ed0098fe73bce10141a13b2b0f355cd`였고, 보완 후 해시는 `1d1310fc6e945da94e7e3aa4019980818a0be06fc5faf2c8280bf21b8dbf3619`다. 통합 폴더의 Python·C++ 파일, `checked_ope.py`, `trace_queue.py`, `queue_trace.hpp`, `scripts/join_ledger.py`, `scripts/g4-python`, `tests/test_integrated_fixed.py`, `tests/test_checked_ope.py`의 저장소 상대경로를 정렬해 각 `SHA256  상대경로\n`을 연결한 뒤 SHA-256을 계산했다.

저장된 `fixture-kroj8ezq`의 고유 요청은 25건이다. off/on 발행료는 각각 800센트, 워커 사용은 41분과 40분, 유효 완료는 24건과 25건이다. 저장된 결정 스냅샷을 한 건씩 평가해 후보 순서, 행동, 확률을 확인했다. 이 수치는 이번 작업에서 새로 생성한 실험 결과가 아니다.

이 체크아웃에서 선택한 인터프리터는 `.venv/bin/python`이다. Python 3.12.14에서 NumPy 2.3.5, SciPy 1.17.0, pandas 2.2.3을 import하고 같은 프로세스의 provenance를 확인했다. 이번 검수는 기존 G4 전용 가상환경을 재사용했다. CPU는 Intel Core i9-13900HX, 임시 빌드는 g++ 11.4.0이었다. 등록 컨테이너의 g++ 14.2.0과의 바이너리 동등성은 미검증이다. 실제 파일럿 승급, 정책 성능, 운영 효과는 미측정이다.

다른 WSL 체크아웃에서는 저장소 루트에서 `python3.12 -m venv .venv`와 `uv pip install --python .venv/bin/python -r runtime/requirements.txt`로 준비한다. 캐시가 준비된 호스트에서는 `uv --offline pip install --python .venv/bin/python -r runtime/requirements.txt`를 사용할 수 있다. 기존 Windows 등록 컨테이너 선택기는 `scripts/resolve_runtime.ps1`에 있다.

이 체크아웃에서 실행한 검사 명령은 다음과 같다. 계획 출력은 두 임시 파일로 받아 `cmp`와 SHA-256으로 대조했다.

```bash
scripts/g4-python -m experiments.integrated.run preflight
scripts/g4-python -m unittest discover -s tests -p test_integrated_fixed.py -v
scripts/g4-python -m unittest discover -s tests -p test_checked_ope.py -v
scripts/g4-python -m unittest discover -s tests -p test_join_ledger.py -v
scripts/g4-python -m unittest discover -s references/G4_Shared_Queue_Confirmation/tests -p test_ledger.py -v
scripts/g4-python -m experiments.integrated.run compile
scripts/g4-python -m experiments.integrated.run plan all
scripts/g4-python -m experiments.integrated.run plan all
git diff --check
```

## 이후 실행 순서

다음 명령은 **별도 실험 지시가 내려진 뒤** 고정 CPU 환경의 저장소 루트에서 사용한다. 셸의 `F08`은 원본 실행기가 출력한 이번 파일럿의 새 디렉터리다. 각 줄은 독립 실행 명령이다. `g4`는 같은 저장 루트를 쓰는 짧은 Bash 함수다.

```bash
set -e
export PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
F08="$(scripts/g4-python experiments/cancel_queue/run.py pilot)"
R=runs/integrated-v1
g4() { scripts/g4-python -m experiments.integrated.run run "$1" --root "$R" "${@:2}"; }
g4 develop
g4 fit
g4 calibrate
g4 timing
g4 tune
g4 policy
g4 response
g4 queue --f08 "$F08"
g4 combine
g4 stress
g4 freeze
g4 confirm
```

F08 승급은 frozen과 off의 결정·요청 결과 일치, 불법 취소 0건, 혼잡한 독립 풀 두 개 이상에서 실제 취소와 워커시간 순절감이 함께 관측되는 조건을 모두 요구한다.

감사 배분과 동시쌍은 위 주 트랙과 별도로 실행할 수 있다. 같은 셸에서 감사 배분은 `tune` 완료 후, 동시쌍은 F08 이후 독립적으로 시작할 수 있다.

```bash
g4 audit
g4 matched
```

| 진입점 | 선행 입력 | 새로 고정되는 내용 |
|---|---|---|
| F08 `pilot` | `experiments/cancel_queue/protocol.json`, 원본 실행기 | `$F08/run.json`, `paired.csv`, `summary.json`. 3조건 × 8풀 × 2,400건. frozen/off/on 전체에서 고유 요청 57,600건 |
| `develop`, `fit` | 개발 예약표 → `develop` | 기회표·개발 분기 라벨 → 공통 S1 모형 |
| `calibrate`, `timing`, `tune` | `fit` → `calibrate` → `timing` | 네 모형과 감사 예산 보정 → 동일한 P4에서 적시성 모형 비교 → 선택 계열의 가중치·임계값 고정 |
| `policy`, `response` | `tune` → `policy` 및 `tune` | 조건당 전용 16풀에서 P 및 P×R 대조. queue와 같은 탐색 풀을 사용 |
| `queue` | `tune` 및 `$F08/run.json` | 동일 후보 비교 분할에서 Q 단계·제거 대조, 원본 승급 판정 |
| `combine`, `stress` | `response`, `queue`, `tune` → `combine` 및 `tune` | 조건당 선별 24풀에서 P×Q 결합 선별. 통과 후보의 스트레스별 짝비교 |
| `audit`, `matched` | `audit`은 `tune`, `matched`는 독립 | 균등·차등 지출과 이력 갱신 대조, 동시쌍 배정과 배경 손실. 주 확인의 선행 조건에서 제외 |
| `freeze`, `confirm` | `combine`, `develop`, `queue`, `tune` → `freeze` 및 `tune` | 한 후보·비교군·소스·모형·분석·표본 수를 고정한 뒤 새 시드 확인. 채택 기준을 통과한 후보가 있을 때 진행 |

각 단계의 고정 산출물은 `$R/<stage>/artifact.json`, 무결성 영수증은 `$R/<stage>/receipt.json`이다. 개별 풀에는 `pool-SS-PPP/receipt.json`이 성공한 `attempt-*` 하나를 가리킨다. `paired.json`이 군 이름과 물리 디렉터리를 연결하고 그 안에 `decisions.jsonl`, `jobs.jsonl`, `requests.jsonl`, `audits.jsonl`, `validation.json`, `pool.json`이 있다. 실패한 시도는 자체 `status.json`을 유지한다. 동일한 명령과 경로로 재시도한다. 원본 F08은 호출마다 새 디렉터리를 생성하므로 중복 파일럿 디렉터리를 합산하지 않는다.

후속 읽기 전용 재집계는 `scripts/g4-python -m experiments.integrated.run aggregate "$ATTEMPT" "$ARM"`이다. `ATTEMPT`는 위 풀 영수증이 가리키는 디렉터리, `ARM`은 `paired.json`의 군 이름이다. 임의의 같은 풀 대조군은 `--reference 대조군이름`으로 지정한다. 독립 운영 내보내기가 도착하면 아래 명령을 사용할 수 있다. 입력 제공자가 실제로 지정한 권위 원천과 UTC 오프셋을 포함한 시각을 넣고, 출력 파일은 새 경로를 사용한다.

```bash
scripts/g4-python -m experiments.integrated.run operations --input "$OPS_INPUT" --out "$NEW_OUTPUT_JSON" --as-of "$CUTOFF" --budget-origin "$BUDGET_ORIGIN" --approval-origin "$APPROVAL_ORIGIN"
```
