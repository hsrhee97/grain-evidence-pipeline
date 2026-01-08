from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from grain_pipeline.grain_loader import load_grain_csv
from grain_pipeline.models import Base, Grain, Nutrient


def test_grain_loader_unit_row(tmp_path: Path):
    csv_content = """식품군,식품명,에너지,단백질
, ,kcal,g
곡류,보리,350,10
"""
    csv_path = tmp_path / "grain.csv"
    csv_path.write_text(csv_content, encoding="utf-8")

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        load_grain_csv(session, str(csv_path))
        nutrients = session.query(Nutrient).all()
        grains = session.query(Grain).all()

    assert len(nutrients) == 2
    assert len(grains) == 1
    assert nutrients[0].unit in {"kcal", "g"}
