from pydantic import BaseModel, ConfigDict, Field, field_validator


class CandidateProfileUpdate(BaseModel):
    headline: str | None = Field(default=None, max_length=255)
    bio: str | None = Field(default=None, max_length=5000)
    location: str | None = Field(default=None, max_length=255)
    resume_url: str | None = Field(default=None, max_length=2048)


class CandidateProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    headline: str | None
    bio: str | None
    location: str | None
    resume_url: str | None


class CompanyProfileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=5000)
    website: str | None = Field(default=None, max_length=2048)
    location: str | None = Field(default=None, max_length=255)
    logo_url: str | None = Field(default=None, max_length=2048)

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
