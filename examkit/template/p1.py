# Page 1 (has the big header).  Coordinates are in scan pixels (1980x2800 canvas, see `ek grid`).
from build import *
def page():
    s = frame(1, 10, divider_top=400, cont="뒷면 계속", cont_y=2270)          # page n of total
    s += header("2026학년도 ( 3 )학년 2학기 2차 지필평가", "과목 ( 국어 )", "2026년 ( 11 )월 ( 26 )일 시행")
    s += rect(128, 405, 975, 940, 2.5)                                    # 유의사항 box
    # s += bogi(x0, y_title, x1, y_bottom, gap=170, tx=title_center_x)   # 〈 보 기 〉 box
    s += place_all(1, W + "/c/p1.txt")
    return s
