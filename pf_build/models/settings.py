"""Settings of the service, read from ``PF_BUILD_*`` environment variables.

Key components:
    - Settings: where builds land, which template they are made from, and
      where the service listens.

Typical usage:
    settings = Settings()
    settings.workDir.mkdir(parents=True, exist_ok=True)

Dependencies:
    pydantic-settings. The service listens on the loopback interface only, so
    ``host`` accepts nothing but a loopback name.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

TEMPLATE_CACHE_NAME: str = ".template"
GITHUB_WEB: str = "https://github.com"
REPOSITORY_ROOT: Path = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Where builds land, which template they use, and where the service listens.

    Attributes:
        workDir: Directory that holds every clone, as ``<workDir>/<name>``,
            from ``PF_BUILD_WORK_DIR``. A leading ``~`` is expanded.
        templateOwner: GitHub owner of the template, from ``PF_BUILD_TEMPLATE_OWNER``.
        templateRepo: Name of the template repository, from ``PF_BUILD_TEMPLATE_REPO``.
        templateUrl: Git URL the cached template clone is made from, from
            ``PF_BUILD_TEMPLATE_URL``. Empty means the template's GitHub address.
        host: Loopback name the service binds to, from ``PF_BUILD_HOST``.
        port: TCP port the service listens on, from ``PF_BUILD_PORT``.
        uiDir: Directory of the built web UI, from ``PF_BUILD_UI_DIR``; served
            at ``/`` when it exists.

    Example:
        >>> settings = Settings(workDir=Path("/tmp/work"))
        >>> settings.templateName, settings.templateCache.as_posix()
        ('FNNDSC/python-chrisapp-template', '/tmp/work/.template')
    """

    model_config = SettingsConfigDict(populate_by_name=True, extra="ignore")

    workDir: Path = Field(default=Path("~/pf_build"), validation_alias="PF_BUILD_WORK_DIR")
    templateOwner: str = Field(default="FNNDSC", validation_alias="PF_BUILD_TEMPLATE_OWNER")
    templateRepo: str = Field(
        default="python-chrisapp-template", validation_alias="PF_BUILD_TEMPLATE_REPO"
    )
    templateUrl: str = Field(default="", validation_alias="PF_BUILD_TEMPLATE_URL")
    host: Literal["127.0.0.1", "localhost", "::1"] = Field(
        default="127.0.0.1", validation_alias="PF_BUILD_HOST"
    )
    port: int = Field(default=8000, ge=1, le=65_535, validation_alias="PF_BUILD_PORT")
    uiDir: Path = Field(default=REPOSITORY_ROOT / "ui" / "dist", validation_alias="PF_BUILD_UI_DIR")

    @field_validator("workDir", "uiDir")
    @classmethod
    def _path_expand(cls, value: Path) -> Path:
        """Expand a leading ``~`` and make the path absolute.

        Args:
            value: The path as configured.

        Returns:
            The absolute path, not required to exist.
        """
        return value.expanduser().absolute()

    @property
    def templateName(self) -> str:
        """The template as ``owner/repository``."""
        return f"{self.templateOwner}/{self.templateRepo}"

    @property
    def templateSource(self) -> str:
        """The git URL the cached template clone is made from."""
        return self.templateUrl or f"{GITHUB_WEB}/{self.templateName}.git"

    @property
    def templateCache(self) -> Path:
        """Directory of the cached template clone."""
        return self.workDir / TEMPLATE_CACHE_NAME
