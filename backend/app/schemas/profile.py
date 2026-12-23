from pydantic import BaseModel, ConfigDict, Field, field_validator


class CandidateProfileUpdate(BaseModel):
    skills: list[str] | None = None
    headline: str | None = Field(default=None, max_length=255)
    bio: str | None = Field(default=None, max_length=5000)
    location: str | None = Field(default=None, max_length=255)
    resume_url: str | None = Field(default=None, max_length=2048)

    @field_validator("resume_url")
    @classmethod
    def resume_url_must_be_http(cls, value: str | None) -> str | None:
        if value is not None and not value.strip().lower().startswith(
            ("http://", "https://")
        ):
            raise ValueError("URL must start with http:// or https://")
        return value


class CandidateProfileResponse(BaseModel):
    id: int
    user_id: int
    headline: str | None
    bio: str | None
    location: str | None
    resume_url: str | None
    skills: list[str] = []
    is_premium: bool = False


class CompanyProfileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=5000)
    website: str | None = Field(default=None, max_length=2048)
    location: str | None = Field(default=None, max_length=255)
    logo_url: str | None = Field(default=None, max_length=2048)

    @field_validator("website", "logo_url", check_fields=False)
    @classmethod
    def url_must_be_http(cls, value: str | None) -> str | None:
        if value is not None and not value.strip().lower().startswith(
            ("http://", "https://")
        ):
            raise ValueError("URL must start with http:// or https://")
        return value

    @field_validator("name")
    @classmethod
    def name_must_not_be_blank(cls, value: str | None) -> str | None:
        # Omitting name means "no change"; sending null/blank is invalid
        # because companies.name is NOT NULL (it used to crash with a 500).
        if value is None or not value.strip():
            raise ValueError("Company name must not be empty")
        return value.strip()


class CompanyProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    owner_id: int
    name: str
    description: str | None
    website: str | None
    location: str | None
    logo_url: str | None
