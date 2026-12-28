"""Validated per-run settings; no shell arguments or arbitrary filesystem roots."""
from pydantic import BaseModel, Field, field_validator


class ScanSettings(BaseModel):
    timeout_seconds: int = Field(default=300, ge=60, le=1800)
    max_file_bytes: int = Field(default=1024 * 1024, ge=256 * 1024, le=10 * 1024 * 1024)
    max_source_bytes: int = Field(default=100 * 1024 * 1024, ge=10 * 1024 * 1024, le=500 * 1024 * 1024)
    max_entries: int = Field(default=10000, ge=100, le=100000)
    workers: int = Field(default=2, ge=1, le=4)
    max_memory_mb: int = Field(default=512, ge=256, le=2048)
    include_hidden_directories: bool = False
    excluded_directories: list[str] = Field(default_factory=lambda: ['node_modules', 'vendor', '.venv', 'venv', '__pycache__', 'dist', 'build', 'coverage'], max_length=100)

    @field_validator('excluded_directories')
    @classmethod
    def validate_exclusions(cls, names):
        if any(not name or len(name) > 255 or name in {'.', '..'} or '/' in name or '\\' in name or '\0' in name for name in names):
            raise ValueError('Exclusions must be directory names, without paths or wildcards')
        if any(any(character in name for character in '*?[]') for name in names):
            raise ValueError('Use directory names rather than wildcard expressions')
        return sorted(set(names))
