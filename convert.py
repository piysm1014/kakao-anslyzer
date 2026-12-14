"""카카오톡 대화 내보내기(txt)를 Date, User, Message 칼럼의 CSV로 변환한다.

사용법:
    python convert.py 입력.txt [출력.csv]

출력 파일 이름을 생략하면 입력 파일 이름에 .csv 확장자를 붙여 저장한다.
"""
import re
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

# --------------- 2026년 12월 6일 일요일 ---------------
DATE_RE = re.compile(r"^-+\s*(\d{4})년 (\d{1,2})월 (\d{1,2})일 .*?-+\s*$")
# [윤성욱] [오후 12:07] 내용
MSG_RE = re.compile(r"^\[(.+?)\] \[(오전|오후) (\d{1,2}):(\d{2})\] ?(.*)$")


def read_text(path: Path) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp949"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"인코딩을 확인할 수 없습니다: {path}")


def to_24h(ampm: str, hour: int) -> int:
    hour %= 12
    return hour + 12 if ampm == "오후" else hour


def parse(text: str) -> pd.DataFrame:
    records = []
    current_date = None  # (year, month, day)
    current = None  # 줄바꿈이 있는 메시지를 이어 붙이기 위한 직전 메시지

    for line in text.splitlines():
        date_match = DATE_RE.match(line)
        if date_match:
            current_date = tuple(int(g) for g in date_match.groups())
            current = None
            continue

        msg_match = MSG_RE.match(line)
        if msg_match and current_date:
            user, ampm, hour, minute, message = msg_match.groups()
            dt = datetime(*current_date, to_24h(ampm, int(hour)), int(minute))
            current = {
                "Date": dt.strftime("%Y-%m-%d %H:%M"),
                "User": user,
                "Message": message,
            }
            records.append(current)
        elif current is not None:
            # [이름] [시간] 형식이 아니면 직전 메시지의 다음 줄로 본다.
            current["Message"] += "\n" + line

    df = pd.DataFrame(records, columns=["Date", "User", "Message"])
    df["Message"] = df["Message"].str.strip()
    return df


def main() -> None:
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    src = Path(sys.argv[1])
    dst = Path(sys.argv[2]) if len(sys.argv) > 2 else src.with_suffix(".csv")

    df = parse(read_text(src))
    # utf-8-sig: 엑셀에서도 한글이 깨지지 않는다.
    df.to_csv(dst, index=False, encoding="utf-8-sig")
    print(f"{len(df)}개 메시지를 변환했습니다 -> {dst}")


if __name__ == "__main__":
    main()
