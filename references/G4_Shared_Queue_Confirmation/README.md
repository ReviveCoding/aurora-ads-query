# G4 공유 대기열 확인시험

결과와 채택 판단은 REPORT_KO.md에 정리했다. 기준이 되는 기존 실험은 G4_Approval_Budget_Experiment_Evidence.zip이다. vendor에는 이전 정책 결정기, 전이 규칙, 학습 파라미터와 고정 해시가 들어 있다.

## 재현

Linux, GNU C++ 14.2.0, Python 3.12.14, NumPy 2.3.5, pandas 2.2.3, SciPy 1.17.0에서 실행했다. 별도 GPU나 네트워크 연결은 필요하지 않다. 다른 C++ 표준 라이브러리를 사용하면 std::shuffle이 생성하는 동일 시드의 요청 순서가 달라질 수 있다.

압축을 풀고 최상위 디렉터리에서 다음 명령을 실행한다. replay_output은 새 폴더 또는 비어 있는 폴더를 지정한다.

~~~bash
sha256sum -c MANIFEST.sha256
python replay.py --out replay_output --jobs 3
~~~

첫 명령은 배포 파일을 대조한다. 두 번째 명령은 정책표를 다시 만들고 별도 시드의 파일럿으로 대기열 수를 결정한 뒤 본시험, 동일 예산 시험, 용량 분석, 후속 구조 실험과 테스트를 실행한다. 결과 비교에는 output 아래의 CSV와 JSON을 사용한다. 모형 손실 1단위는 원자료의 비용 100단위(센트 표기)다. 운영 금액이나 매출로 환산하지 않았다.

## 파일 안내

| 파일 | 내용 |
| --- | --- |
| protocol.json, evidence 아래의 sha256 파일 | 주후보, 판정 기준, 모의 입력 분포와 실행 전 고정한 해시 |
| output/natural_pilot_pools.csv, pilot_size.csv, locked_size.json | 파일럿 원표, 표본 수 계산, 본시험 대기열 수 |
| output/natural_confirm_pools.csv, natural_contrasts.csv, natural_decisions.csv | 대기열과 정책별 원표, 대응 차이의 신뢰구간, 주후보 판정 |
| output/matched_confirm_pools.csv, matched_contrasts.csv | 동일 조회 수·수수료 비교에서 대상 요청과 주변 요청의 결과 |
| output/diagnostic_pools.csv, capacity_ablation.csv, capacity_layout_strata.csv | 동일 시드와 요청에서 대기 용량만 바꾼 결과 및 초기 상태별 결과 |
| output/same_minute_eligibility.csv | 모의 도착 순서에서 두 개 이상 무응답 후보가 같은 분에 발생한 횟수 |
| evidence/successor_protocol.json, output/successor_confirm_pools.csv, successor_contrasts.csv | 진단 후 한 가지 변경을 고정하고 새 시드에서 시험한 결과 |
| ledger/join.py, ledger/empty_inputs, output/operational | 읽기 전용 대조 코드, 입력 형식, 이번에 사용 가능한 운영 자료의 분모 |
| evidence/prior_mock_inventory.json, evidence/check_saved_sources.py | 기존 AURORA-Ads 모의 저장소 감사 집계와 당시 읽기 전용 감사 코드 |
| tests, output/oracle_comparison.json, evidence/verification.json | 원 정책과 요청별 교차 검증, 대기열·원장 경계 테스트, 재현 결과 |

## 원장 대조 형식

decisions.csv에는 조회하지 않은 요청, 영수증이 없는 요청, 비혼잡 요청도 포함한다. 의사결정의 키는 request_id, tenant, campaign, operation, version의 조합이다. 반복 결정은 별도의 request_id가 필요하다. capture_probability는 결정 표본에 포함될 확률이다. 전수 입력이면 1이다. 결정 모집단의 완전성은 내보낸 쪽에서 확인해야 한다.

receipts.csv에는 예산 경보, 유료 예산 조회, 승인 경보, 유료 승인 조회를 각각 budget_warning, budget_paid, approval_warning, approval_paid로 기록한다. value 1은 충분 또는 승인, 0은 부족 또는 거절이다. 유효한 범위와 발행 시각을 대조한다. 늦은 영수증만 있는 경우, 상충하는 경우, 영수증 자체가 없는 경우를 구분한다.

independent_ledger.csv는 권한 있는 예산 또는 승인 원장 내보내기다. kind는 budget 또는 approval이다. effective_from 이상 effective_until 미만의 시각에 유효한 값을 사용한다. 종료 시각을 비우면 무기한으로 취급한다. 결정 이후 발행된 라벨도 결정 당시 효력이 있었고 분석 마감까지 발행되었으면 이용할 수 있다. 두 값이 충돌하면 해당 진실값은 미확정이다. verification=verified는 발행자가 확인한 기록을 뜻한다. 도구는 출처 허용 목록과 기록 키를 검사한다. 원장의 서명 검증과 출처의 조직적 독립성 확인은 내보내기 단계에서 수행해야 한다.

~~~bash
python ledger/join.py --input ledger/empty_inputs --out joined_example \
    --as-of 2026-11-26T00:00:00-05:00 \
    --budget-origin independent_budget_ledger --approval-origin independent_approval_ledger
~~~

실제 데이터를 대조할 때는 입력 폴더, 마감 시각과 독립 발행자명을 지정한다. 비어 있는 예제에서 계산된 비율은 공란이 정상이다. 모집단을 관측한 경우 부족률의 하한은 확인된 부족의 가중 비중이고, 상한은 여기에 미확정 결정의 가중 비중을 더한 값이다. 두 경계는 결정 표본에 조건부이며 표본오차 신뢰구간과 구분한다.

## 결과 필드

U는 유효한 실행, W는 잘못된 실행, B와 A는 유료 예산·승인 조회 건수다. ordinary는 신규·일반 요청(tier=0), busy는 개별 요청의 혼잡 표지다. 부하 시나리오의 도착률과 busy 표지는 별개다. 늦은 조회는 마감 후 또는 슬롯이 닫힌 시각 이후에 완료된 조회며, 이 중 일부는 이미 다른 경로로 끝난 요청이다. 일반 스트림의 late 비율 분모는 전체 유료 조회다.

natural_contrasts.csv의 wrong_pp는 단순 규칙 대비 오실행률의 차이다. completion_pp는 후보 유효 실행률과 사전 혼합 기준 간 차이다. loss_vs 항목은 요청당 후보 손실에서 비교 정책 손실을 뺀 값이다. matched_contrasts.csv의 system_saved_1000은 대상과 주변 요청을 합친 비교 정책 손실에서 후보 손실을 뺀 뒤 요청 쌍 1,000개로 환산한 값이다. 배경 요청 전용 결과의 분모는 배경 요청이다. lo와 hi는 독립 대기열에서 계산한 양측 95% t 구간이다.
