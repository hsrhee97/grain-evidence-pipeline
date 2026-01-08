from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from grain_pipeline.mapper import map_claim_items
from grain_pipeline.models import Base, ClaimItemModel, MappedClaimItem, Nutrient


def test_mapper_alias_and_fuzzy():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        nutrient = Nutrient(key="dietary_fiber", label_raw="Dietary Fiber", unit="g", is_numeric=True)
        session.add(nutrient)
        session.flush()
        claim = ClaimItemModel(
            extracted_claim_id=1,
            claim_type="nutrient",
            term="fibre",
            direction="positive",
            confidence=0.9,
        )
        session.add(claim)
        session.flush()
        map_claim_items(session, aliases={"fibre": "dietary_fiber"}, fuzzy_threshold=90)
        mapped = session.query(MappedClaimItem).first()

    assert mapped.mapped_by == "alias"
    assert mapped.mapped_nutrient_id == nutrient.id
