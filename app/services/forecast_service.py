
# app/services/forecast_service.py

from app.services.forecasting import run_forecast


class ForecastService:
    """Interface between the application and the forecasting engine."""

    def generate_forecast(self, history_df=None, as_of_day=None):
        detailed_forecast, daily_summary = run_forecast(
            history_df=history_df,
            as_of_day=as_of_day,
            save_outputs=True
        )

        return {
            "detailed_forecast": detailed_forecast,
            "daily_summary": daily_summary
        }
