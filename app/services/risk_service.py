
from app.config import ROOT
from app.services.risk_assessment import generate_risk_assessment


FORECAST_PATH = ROOT / "data" / "predicted" / "forecast_48h.csv"

OUTPUT_PATH = ROOT / "data" / "predicted" / "risk_assessment.csv"


def run_risk_assessment():

    if not FORECAST_PATH.exists():
        raise FileNotFoundError(
            f"Forecast file not found: {FORECAST_PATH}"
        )

    return generate_risk_assessment(
        input_path=FORECAST_PATH,
        output_path=OUTPUT_PATH
    )


if __name__ == "__main__":
    run_risk_assessment()
