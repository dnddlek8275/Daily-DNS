# DNS TXT 대화

각자 Cloudflare API로 자기 TXT를 쓰고, 상대는 Google Public DNS의 DNS over HTTPS로 읽습니다. 별도 중계 서버는 없습니다. Python 표준 라이브러리만 사용합니다.

## 설정

1. Cloudflare에서 해당 도메인이 활성 상태이고 NS가 Cloudflare를 가리키는지 확인합니다.
2. [API 토큰 만들기](https://developers.cloudflare.com/fundamentals/api/get-started/create-token/)에서 DNS 편집 권한(`Zone / DNS / Edit`, 또는 현재 UI의 DNS Write)을 부여하고 리소스를 해당 도메인 하나로 제한합니다. 기존에 잃어버린 토큰은 폐기합니다. Global API Key 대신 토큰을 사용합니다.
3. 도메인 Overview에서 Zone ID를 복사합니다.
4. `Copy-Item config.example.json config.json`을 실행한 다음 Zone ID와 전용 레코드 이름 두 개를 설정합니다. 예: `alice.chat.내도메인`, `bob.chat.내도메인`. 기존 SPF·인증용 TXT 이름을 사용하지 마세요.
5. 친구는 `own_record`와 `peer_record`를 반대로 설정합니다. 도메인이 다르면 각자의 Zone ID와 토큰을 사용해도 됩니다.

토큰은 파일에 저장하지 않습니다. `chat` 실행 시 숨김 입력하거나 `CLOUDFLARE_API_TOKEN` 환경변수로 제공합니다. 브라우저 화면에는 토큰이 전달되지 않습니다. 같은 zone의 토큰은 일반적으로 그 zone의 다른 DNS도 수정할 수 있으므로 친구와 토큰을 공유하기보다 각자의 도메인을 쓰는 편이 좋습니다.

## 실행 (PowerShell)

이 컴퓨터에는 Anaconda Python이 있어 다음 명령으로 실행할 수 있습니다. 다른 컴퓨터는 `python`으로 대체하세요.

```powershell
Copy-Item config.example.json config.json
notepad config.json
& C:\Users\PC\anaconda3\python.exe dns_chat.py chat
```

첫 메시지 전송 시 전용 TXT가 없으면 생성합니다. 기존 대화용 TXT라면 수정하고, 다른 용도의 TXT는 덮어쓰지 않습니다. 처음 생성한 이름이 이전에 존재하지 않았다면 negative caching으로 더 늦게 보일 수도 있습니다.

별도 터미널에서 브라우저 보기:

```powershell
& C:\Users\PC\anaconda3\python.exe dns_chat.py web
```

브라우저에서 <http://127.0.0.1:8765>를 엽니다. 이 URL은 실행 중인 내 컴퓨터에서만 볼 수 있습니다. 공개 인터넷 URL은 아직 구현하지 않았습니다. 읽기와 웹 화면은 토큰이 필요 없습니다.

한 번만 읽기:

```powershell
& C:\Users\PC\anaconda3\python.exe dns_chat.py read
```

## 동작과 한계

- 기본 TTL 60초, DNS 조회 15초. TTL은 정확한 배달 타이머가 아닙니다. [Cloudflare API TTL 문서](https://developers.cloudflare.com/api/dns/records/methods/edit/).
- 한 프로세스에서는 전송 후 TTL 동안 다음 전송을 제한합니다. 같은 레코드는 한 클라이언트에서만 쓰세요. 동시 쓰기는 서로 덮어쓸 수 있습니다.
- 최대 최근 5개, 인코딩 후 1800자까지 유지합니다. 공간이 부족하면 오래된 메시지부터 제거합니다. 영구 기록·배달 보장·수신 확인은 없습니다. 오래 오프라인이면 메시지를 놓칠 수 있습니다.
- 한 메시지는 UTF-8 600바이트까지입니다. TXT의 여러 문자열 조각을 이어서 읽습니다.
- TXT 내용은 공개입니다. Base64는 전송 형식이며 암호화가 아닙니다. 비밀번호나 사적인 대화를 넣지 마세요.
- 날씨 자동 수집·게시는 아래 GitHub Actions 정보판으로 제공합니다. 공개 웹 URL은 아직 구현하지 않았습니다.
- 실제 Cloudflare 쓰기/전파 검증은 도메인 설정과 재발급한 토큰이 있어야 가능합니다.

DNS 읽기: [Google DNS JSON API](https://developers.google.com/speed/public-dns/docs/doh/json).

## GitHub Actions 정보판

`publish_info.py`가 한국 날짜, 서울 날씨, USD/KRW 기준 환율, 오늘의 영어 문구를 사람이 읽는 일반 TXT로 게시합니다. 현재 시계는 표시하지 않습니다. 날씨에는 데이터 시각을, 환율에는 기준일을 붙입니다. 오늘 데이터가 없으면 최신 제공 기준일이 그대로 표시됩니다. 문구는 코드에 포함한 짧은 창작 문장 중 한국 날짜에 따라 선택합니다.

1. 이 프로젝트 파일을 GitHub 저장소의 기본 브랜치에 올립니다.
2. 저장소 Settings → Secrets and variables → Actions에서 다음을 등록합니다.

| 종류 | 이름 | 값 |
| --- | --- | --- |
| Secret | `CLOUDFLARE_API_TOKEN` | 해당 도메인의 DNS 편집 토큰 |
| Variable | `CLOUDFLARE_ZONE_ID` | 도메인의 Zone ID |
| Variable | `INFO_RECORD_NAME` | 정보판을 게시할 전체 도메인 이름 (예: `example.com`) |

3. Actions → Update DNS information board → Run workflow로 최초 실행합니다.
4. 이후 매시간 7·22·37·52분(UTC)에 실행을 예약합니다. 예약 실행은 지연될 수 있으며 정확한 15분 간격을 보장하지 않습니다. 공개 저장소는 장기간 활동이 없으면 예약 실행이 비활성화될 수 있습니다. [GitHub 예약 실행 문서](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule).

정보판 TXT의 TTL은 60초입니다. TTL은 캐시 유지 시간으로, Actions 실행 주기를 단축하지 않습니다. 로컬 프로그램을 켜둘 필요가 없습니다.

PowerShell에서 조회:

```powershell
Resolve-DnsName example.com -Type TXT
```

`nslookup -type=TXT example.com`으로도 볼 수 있습니다. 긴 TXT는 따옴표 문자열 여러 조각으로 표시될 수 있으며, 이 조각들이 하나의 레코드입니다. 같은 이름에 다른 TXT(SPF·도메인 인증)가 있으면 함께 조회됩니다. 게시 스크립트는 `DNS-INFO v1 | `로 시작하는 정보판 레코드 하나만 수정하며 다른 TXT는 보존합니다. 기존 실험용 TXT가 다른 형식이면 자동으로 가져오지 않고 새 정보판을 추가합니다. 중복 정보판이 있으면 수정을 중단합니다.

DNS 수정 없이 외부 데이터 수집과 출력만 확인:

```powershell
& C:\Users\PC\anaconda3\python.exe publish_info.py --dry-run
```

날씨는 [Open-Meteo](https://open-meteo.com/en/docs), 환율은 [Frankfurter](https://frankfurter.dev/)에서 가져옵니다. 별도 API 키는 필요하지 않습니다. Open-Meteo 무료 API는 비상업적 사용 기준이며 상업적 이용은 제공처 조건을 확인하세요. 환율은 실시간 거래 시세가 아닌 참고용 기준 환율입니다. 데이터 수집 실패 시 해당 항목을 `unavailable`로 게시하며 이전 값을 최신 정보처럼 표시하지 않습니다. 표시 예시:

```text
DNS-INFO v1 | Date: 2027-01-01 KST | Seoul: Clear, -2.0 C (as of 2027-01-01T09:00 KST) | FX: 1 USD = 1400.00 KRW (reference date: 2026-12-30) | Phrase: Take one small step today. | Sources: Open-Meteo.com / Frankfurter.dev
```

위 수치는 형식 설명용 예시입니다. 실제 DNS 게시를 시작하려면 저장소의 Secret과 Variables를 등록하고 Actions를 실행하세요. 워크플로 파일만 올려서는 토큰과 도메인 설정이 자동 등록되지 않습니다.
