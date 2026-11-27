# examkit — 시험지 사진 → 손글씨 없는 원본 양식 PDF

필기된 시험지 사진을 받아, 원본(한글 프로그램) 양식과 같은 위치·자간으로 다시 조판한 PDF를 만든다.
B4(257×364mm), 2단, 조선대학교부속중학교 정기시험 양식 기준.

## 원샷

```bash
examkit/ek auto WORK/수학      # 사진(src/)만 넣고 실행
```
1회차: 설치 → 사진 펴기 → 자동 레이아웃 → `c/p{n}.txt` 초안 생성 후 **텍스트 입력 필요**로 멈춤(종료코드 2)
→ «row i» 자리에 사진 보고 본문 입력, `[?점]` 채우기, `config.json`(제목·정답·배점) 입력
2회차: 같은 명령 → 빌드 → **엄격 QA**. QA PASS 때만 결과물로 인정.

## 엄격 QA (`ek qa`, build 마지막에 자동)  — FAIL 이 하나라도 있으면 종료코드 1
* 미입력 «row»·[?점], 따옴표 짝(“ ” ‘ ’ 포함 총합 짝수), 감지 줄 수 ≠ 텍스트 줄 수
* 글자가 박스 테두리·가운데 세로선·가로선에 닿거나 넘음
* [점]이 단마다 한 세로줄이 아님(±3px), 선지 ①~⑤ 시작 위치 불일치(±4px)
* 단어 간격 사라짐, 발문 번호 누락, 정답/배점 개수 ≠ 문항 수, 정답 값 1~5 밖, 시험지 [N점] ≠ config.points
* 쪽 수 ≠ 사진 수
* WARN(통과는 됨): 자간 −1.6 이하, 장평 0.86 미만, 글자 축소, 원본과 배치 차이 큰 줄(qa_lines.png에 위=내 것/아래=원본)
* 박스 안쪽 여백은 엔진이 자동 적용(rect/bogi 그린 박스 기준 BOXPAD=12px, 단 경계도 동일) — cr/cl 수동 지정 불필요

## 단계별 (수동 제어가 필요할 때)

```bash
examkit/ek setup                      # 컨테이너마다 1회: opencv + 폰트(함초롬바탕/나눔고딕)
examkit/ek new  WORK/수학              # 시험 폴더 생성 (WORK는 scratchpad 아래)
cp 사진들 WORK/수학/src/01.jpg ...      # 쪽 순서대로 이름 붙이기
examkit/ek warp WORK/수학              # 사진 펴기 → scan/w{n}.png (자동 테두리 인식)
examkit/ek layout WORK/수학            # ★ 자동 분석 → p{n}.py / c/p{n}.txt 초안 생성
                                      #   (단 구분선·박스·〈보기〉·글줄·짧은줄{n}·[점] 자리 자동,
                                      #    확실하지 않은 박스는 '# candidate' 주석 → grid 보고 확인)
examkit/ek grid WORK/수학              # 좌표 격자 이미지 → 박스·단 위치 확인
examkit/ek boxes WORK/수학 3           # 3쪽의 괘선(박스/세로선) 좌표 목록
examkit/ek rows WORK/수학 3 110 975 90 2340   # 영역 안 글줄 y/좌/우 목록
#  → c/p{n}.txt 의 «row i» 자리에 사진 보고 텍스트 입력, [?점] 숫자 채우기
#  → p1.py 머리말 제목/과목/날짜, config.json(제목·정답·배점) 채우기
examkit/ek quick WORK/수학             # 빠른 미리보기 (m{n}.png)
examkit/ek build WORK/수학             # 전체 파이프라인 → out/<title>.pdf + jpg
examkit/ek check WORK/수학             # 줄별 대조 시트 (위=내 것, 아래=원본)
examkit/ek score WORK/수학             # 원본과 가장 안 맞는 줄 목록
```

* 자동 테두리 인식이 실패하면 `corners.json`에 `{"3": [[TLx,TLy],[TRx,TRy],[BRx,BRy],[BLx,BLy]]}` (원본 사진 픽셀) 추가.
* `build`가 `[p3 R] rows 34 vs lines 33` 같은 경고를 내면: 그 블록의 감지된 줄 수와 텍스트 줄 수가 다르다.
  `ek rows`로 보고 `skip=`(연필 자국 등 잘못 잡힌 줄 제외)나 블록 y범위를 조정, 또는 고정 위치 `{y=..,x=..}` 사용.

## 구겨진 사진 / 영어 시험 (추가 기능)

* `ek warp` 는 테두리 선을 따라가며(track) 휜 테두리까지 펴고, `ek dewarp <dir>` 는 단마다 글줄 물결을 펴서
  `scan/w{n}.png` 를 덮어쓴다(원본은 `w{n}_raw.png`). 자동 테두리가 틀리면 `ek pts <dir> n out.png x,y …`로 모서리 확인 후 corners.json.
* 손글씨 영역: `mask(n, x0,y0,x1,y1)` — 줄 감지·QA 비교에서 제외(빈칸에 쓴 답, ○×, 화살표 등).
* 그림: `img(n, x0,y0,x1,y1, clean=[(..)])` — 스캔에서 잘라 넣음. clean 영역의 연필 자국은 주변 배경으로 메움(inpaint).
* 빈칸/라벨: `blank(x0,x1,y)`, `label(x,y,text,size,cls,center)`, `rlabel(xr,y,…)`.
* 채점 기준 표: `grid(x0,x1,[y행선…],cols=[x열선], head=True)` (머리줄 회색).
* 블록 옵션: `font=times|gothic` (블록 글꼴, 자간 통일은 단+글꼴 단위), `sq=1` (곧은 따옴표 ' " 그대로),
  `size=N`. 줄 옵션 `tab=x1/x2`(탭 칸 시작), `tw=w1/w2`(칸 최대 폭), `ls=`, `ws=`.
* 인라인: `//기울임//`, `^^Times 글꼴^^`, `__밑줄__`, `**굵게**`, ` ¦ ` 탭 구분.
* 영어 선지는 시험 전체에서 글꼴별 하나의 자간으로 통일(QENG), 선지 둘째 줄 들여쓰기는 블록 단위로 통일.
* 원본 지문 자체가 따옴표 짝이 안 맞으면 c/p{n}.txt 첫 줄에 `% qa-ignore-quotes`.
* 글꼴 판정: 영어 블록이 바탕보다 원본 폭이 좁으면 Times 계열 — 빌드 후 chars.json/meta.json 으로 비교.

## 시험 폴더 구조

```
config.json      title(=PDF 파일명), school, answers[], points[], answer_sub
src/             원본 사진 (정렬 순서 = 쪽 순서)
scan/            펴진 이미지 (warp 결과)
p1.py … pN.py    쪽 레이아웃: frame/header/rect/bogi/vline + place_all
c/p1.txt …       본문 텍스트 (문법은 template/c/p1.txt 주석 참고)
p{N+1}.py        정답 쪽:  from answers import answer_page; def page(): return answer_page()
out/             결과 PDF/JPG
```

엔진 함수 (engine/build.py):
`frame(n, total, divider_top, cont, divx, cont_y)` 쪽 테두리·가운데 세로선·하단 저작권/쪽번호/학교/확인란,
`header(title, subj, date)` 1쪽 머리말, `rect(x0,y0,x1,y1,bw,top=True)`, `bogi(x0,y_title,x1,y_bottom,gap,tx)` 〈보기〉 박스,
`hline/vline`, `place_all(n, path)` 텍스트 배치.

## 사용자 요구사항 / 교훈 (반드시 지킬 것)

* **원본과 같게**: 줄 위치·줄바꿈·박스 위치는 원본 사진 그대로. 손글씨(○×, 빗금, 메모, 확인란 도장)는 전부 제거, 인쇄된 밑줄/네모는 유지.
* **자간 통일**: 같은 단 안에서는 글자간격을 고정하고 양쪽정렬은 단어 간격으로 맞춘다. 줄마다 자간이 달라 보이면 실패.
  발문·선지는 모든 문제에서 같은 자간(QLS/QWS). 띄어쓰기가 사라지면 안 됨(단어간격 최소값).
* **선지**: ①~⑤ 시작 위치가 한 줄로 맞아야 함, 번호 뒤 간격 일정, 둘째 줄은 일정한 들여쓰기. 살짝 오른쪽으로 쏠려 보였음 → CHDX=-4.
* **[N점]**: 단마다 같은 세로 위치.
* **박스**: 글자가 테두리에 닿거나 넘으면 안 됨 → 블록에 `cr=`/`cl=` 지정. 쪽 테두리와 겹치는 박스 윗선은 `top=False`.
* **너무 긴 줄**: 글자를 쥐어짜지 말 것. 발문은 글자 크기를 살짝 줄이고, 지문은 장평(scaleX)으로 맞춘다.
* **따옴표**: “ ” ‘ ’ 짝이 줄을 넘어가도 맞아야 함 (parse에서 파일 단위로 처리).
* 결과는 PDF + (데이터 아끼라고 하면) JPG 둘 다 보낸다. 파일명은 사용자가 지정한 이름(config.title).
* 시험지는 저작권 표시가 있으니 **시험 내용·PDF는 저장소에 커밋하지 않는다** (이 킷 코드만 커밋).

## 파이프라인 내부 (build)

1. `all.py`  p*.py → exam.html, meta.json (줄 역할: stem/choice/text)
2. `raw.js`  자간 0으로 렌더 → 글자별 위치(chars.json)
3. `opt2.py` 줄마다 원본 잉크 프로파일과 맞는 자간/단어간격/시작x 탐색 → place.json
4. `render.js` + `measure.py` ×3  원본과 비교해 줄 시작·끝 목표(targets.json), 세로 보정(corr.json)
5. 최종 렌더 → PDF (Chromium print), pdftoppm → JPG

K=1.115: 원본 사진 비율(약 A4)을 B4 세로로 늘리는 계수. 모든 y좌표는 scan 픽셀 기준으로 쓰고 엔진이 늘린다.
