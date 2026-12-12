# hr-plugin

인사 데이터 엑셀로 퇴직 위험 확인 우선순위를 분석하고(`/hr-plugin:hr-risk`), 그 결과를 브라우저에서 열리는 대시보드로 만드는(`/hr-plugin:make_dashboard`) 플러그인입니다.

## 스킬
| 스킬 | 언제 쓰나 |
|---|---|
| `/hr-plugin:hr-risk` | 인사 데이터 엑셀을 넣고 직원·조직의 퇴직 위험을 상/중/하로 보고 싶을 때. 결과: `퇴직위험_결과_YYYYMM.xlsx` + 3줄 요약 |
| `/hr-plugin:monthly-report` | "이번 달 HR 보고"를 한 번에 진행할 때. 팀장(오케스트레이터)이 서브에이전트 3명(hr-analyst → dashboard-builder → hr-reviewer)에게 차례로 맡기고, 검토가 PASS 일 때만 완료로 기록한다. 결과: `runs/<run 이름>/` 의 JSON 4개와 대시보드 |
| `/hr-plugin:make_dashboard` | 위 결과 엑셀(와 같은 달 원본)로 `dashboard.html`과 공유용 `dashboard_share.html`을 만들 때 |

점수는 퇴사 확률이 아니라 확인 우선순위입니다. 면담·지원의 우선순위 용도로만 쓰세요.

## 설치
```
/plugin marketplace add naranguia11/hr-plugin
/plugin install hr-plugin@hr-team
```

## 사용 순서
1. 인사 데이터 엑셀을 작업 폴더에 넣는다
2. `/hr-plugin:hr-risk 파일명.xlsx 분석해줘`
3. `/hr-plugin:make_dashboard 퇴직위험_결과_YYYYMM.xlsx 로 대시보드 만들어줘. 원본은 파일명.xlsx 야.`

## 0.2.0 에서 추가된 것
- `monthly-report/` 월간 보고 오케스트레이터 스킬 (팀 규칙 T1~T7 과 파일 계약은 `monthly-report/reference/`)
- `agents/` 서브에이전트 3개: hr-analyst(분석), dashboard-builder(화면), hr-reviewer(읽기 전용 검토)
- `hooks/hooks.json` + `scripts/block-share.sh` 사람의 승인 없는 공유 명령과 데이터 엑셀(.xlsx)의 git 커밋을 차단하는 훅 (jq 필요)

사용 예: `/hr-plugin:monthly-report 이번 달 HR 보고를 진행해줘. run 이름은 2026-04 야.`
