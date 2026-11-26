"""Answer-key page.  In the exam folder create p<last+1>.py:
    from answers import answer_page
    def page(): return answer_page()
and put "answers": [...], "points": [...], "answer_sub": "..." in config.json."""
from build import *
CIR = "①②③④⑤"
def answer_page():
    ANS = CFG['answers']; PTS = CFG['points']
    assert len(ANS) == len(PTS), 'answers/points length mismatch'
    per = (len(ANS) + 2) // 3
    s = rect(88, 70, 1892, 2362, 4)
    s += f'<div class="ln gb" style="left:0;width:1980px;text-align:center;top:{Y(150):.0f}px;font-size:56px">정기시험 교과목별 정답/배점</div>'
    s += f'<div class="ln g" style="left:0;width:1980px;text-align:center;top:{Y(225):.0f}px;font-size:30px">{CFG.get("answer_sub", "")}</div>'
    rows = ""
    for c in range(3):
        if c * per >= len(ANS): break
        rows += '<table class="ak" style="left:%dpx;top:%.0fpx"><tr><th>문항</th><th>정답</th><th>배점</th></tr>' % (170 + c * 560, Y(330))
        for i in range(c * per, min(len(ANS), c * per + per)):
            rows += f'<tr><td>{i+1}</td><td>{CIR[ANS[i]-1]}</td><td>{PTS[i]}</td></tr>'
        rows += '</table>'
    s += rows
    s += f'<div class="ln g" style="left:170px;top:{Y(1350):.0f}px;font-size:32px">선택형 {len(ANS)}문항 · 총점 {sum(PTS)}점</div>'
    s += f'<div class="ln g" style="left:0;width:1950px;text-align:center;top:{Y(2459)-18:.1f}px;font-size:32px">정답</div>'
    s += textline(1404, 2430, CFG.get('school', ''), 274, size=31, cls="g j", key="ans:school")
    return s
