# 라우팅 조각 근거

`lazyel/routing.json`은 역할과 등급만 요청한다. 모델 이름은 적지 않는다. 어느 원소가 그 등급에
앉는지는 코어의 `config/elements.json`이 정한다.

| 종류 | 역할 | 등급 | 사고 수준 | 이유 |
|---|---|---|---|---|
| `lazyel-radar.lookup` | lookup | flash | low | CLI 출력을 옮기는 일이다. 판단이 들어가지 않는다 |
| `lazyel-radar.refresh` | refresh | flash | high | 스크립트 3개를 돌리고 `lazyel-radar check`를 돌린다. 끝났는지는 영수증이 정한다 |

두 등급 모두 측정값이 아니다 [미측정]. Antigravity 실기에서 돌려 보지 않았다. 측정이 생기면 역할의
`measured`에 근거 경로를 적는다.

신호어는 레이더라는 말이 들어간 것만 둔다(`기술 레이더`, `tech radar`, `레이더 갱신` 등). `Top 20`이나
`순위` 같은 흔한 말은 다른 업무를 잘못 끌어오므로 넣지 않았다.

보호 자료 선언은 없다. 다루는 자료가 공개 저장소의 공개 지표뿐이다.

## 계약 사본

`contract/`의 스키마 3개는 코어 `contract/`의 사본이다. 여기서 고치지 않는다. `contract/PIN.json`이
출처와 sha256을 고정하고 `lazyel-radar doctor`가 대조한다. 코어가 형제 폴더에 있으면
`tests/test_lazyel_contract.py`가 코어의 원본과도 대조하고, 코어의 registry로 이 애드온을 직접 읽어 본다.

코어 0.1.0 (`eba8638`)은 레이더 영수증을 직접 읽지 않는다. 갱신한 레이더 폴더에서 먼저 `python3 bin/lazyel-radar check`로 영수증을 만든 뒤, 같은 폴더와 상태 경로에서 읽기 전용 `python3 bin/lazyel-radar report`를 `/lz` 완료 확인으로 쓴다. 코어는 기본 기대값 0과 비교하므로 레이더 판정불가(3)도 통과하지 않는다. 자료가 부족한 이유는 레이더 출력에 남는다.
