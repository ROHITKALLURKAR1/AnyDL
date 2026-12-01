from pydantic import BaseModel, Field
from typing import Literal, Optional


class AnalyzeRequest(BaseModel):
    url: str = Field(min_length=1, max_length=4000)


class TurnstileVerifyRequest(BaseModel):
    token: str = Field(min_length=1, max_length=2048)


class DownloadRequest(BaseModel):
    url: str = Field(min_length=1, max_length=4000)
    media_type: Literal["video", "audio"] = "video"
    format_id: Optional[str] = None
    container: Optional[str] = None
    audio_format: Optional[str] = None
    quality: Optional[str] = None
    subtitle_languages: list[str] = Field(default_factory=list)
    embed_subtitles: bool = False
    embed_thumbnail: bool = True
    write_metadata: bool = True
    embed_chapters: bool = False
