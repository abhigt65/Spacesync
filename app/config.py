from functools import lru_cache
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    parking_mode: str = "demo"  # demo | firebase
    cors_origins: str = ""

    firebase_database_url: Optional[str] = None
    firebase_credentials_file: Optional[str] = None
    firebase_credentials_json: Optional[str] = None
    auth_check_revoked: bool = False

    detector_api_keys: str = ""
    operator_api_keys: str = ""
    detection_min_confidence: float = 0.6
    detection_max_clock_skew_seconds: int = 300
    camera_timeout_seconds: int = 60
    plate_recognition_min_confidence: float = 0.82
    sensor_stable_readings: int = 3
    demo_entry_qr_ttl_seconds: int = 180
    demo_reservation_ttl_seconds: int = 900

    booking_default_minutes: int = 15
    booking_max_minutes: int = 120
    max_active_bookings_per_user: int = 10
    expiry_sweep_interval_seconds: int = 15

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def detector_key_list(self) -> list[str]:
        # keys shorter than 32 chars are ignored (fail closed)
        return [k.strip() for k in self.detector_api_keys.split(",") if len(k.strip()) >= 32]

    @property
    def operator_key_list(self) -> list[str]:
        return [k.strip() for k in self.operator_api_keys.split(",") if len(k.strip()) >= 32]

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
