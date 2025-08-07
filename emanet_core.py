"""
Core classes and data structures for Emanet Subtitles system.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime
from pathlib import Path
import logging

logger = logging.getLogger(__name__)


class ProcessingStatus(Enum):
    """Status of video processing."""
    PENDING = "pending"
    DOWNLOADING = "downloading"
    DOWNLOADED = "downloaded"
    ANALYZING = "analyzing"
    TRANSCRIBING = "transcribing"
    TRANSCRIBED = "transcribed"
    DIARIZING = "diarizing"
    DIARIZED = "diarized"
    TRANSLATING = "translating"
    TRANSLATED = "translated"
    POST_PROCESSING = "post_processing"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class VideoInfo:
    """Information about a video to process."""
    id: str
    title: str
    url: str
    duration: Optional[int] = None
    playlist_index: Optional[int] = None
    
    def __post_init__(self):
        """Validate video info."""
        if not self.id:
            raise ValueError("Video ID cannot be empty")
        if not self.url:
            raise ValueError("Video URL cannot be empty")


@dataclass
class SubtitleSegment:
    """A single subtitle segment with metadata."""
    start: float
    end: float
    text: str
    speaker: Optional[str] = None
    original_text: Optional[str] = None
    confidence: float = 1.0
    
    @property
    def duration(self) -> float:
        """Calculate segment duration."""
        return self.end - self.start
    
    @property
    def char_per_second(self) -> float:
        """Calculate characters per second."""
        return len(self.text) / self.duration if self.duration > 0 else 0
    
    def validate(self) -> bool:
        """Validate segment data."""
        if self.start < 0 or self.end < 0:
            return False
        if self.end <= self.start:
            return False
        if not self.text or not self.text.strip():
            return False
        return True
    
    def format_srt_timing(self) -> Tuple[str, str]:
        """Format timing for SRT format."""
        def format_time(seconds: float) -> str:
            hours = int(seconds // 3600)
            minutes = int((seconds % 3600) // 60)
            secs = int(seconds % 60)
            millis = int((seconds % 1) * 1000)
            return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"
        
        return format_time(self.start), format_time(self.end)


@dataclass
class ProcessingResult:
    """Result of processing a single video."""
    video_id: str
    status: ProcessingStatus
    error: Optional[str] = None
    audio_path: Optional[Path] = None
    segments: List[SubtitleSegment] = field(default_factory=list)
    srt_path: Optional[Path] = None
    statistics: Dict[str, Any] = field(default_factory=dict)
    
    @property
    def is_success(self) -> bool:
        """Check if processing was successful."""
        return self.status == ProcessingStatus.COMPLETED
    
    @property
    def is_failure(self) -> bool:
        """Check if processing failed."""
        return self.status == ProcessingStatus.FAILED


@dataclass
class QualityMetrics:
    """Quality metrics for subtitles."""
    avg_cps: float = 0.0  # Characters per second
    max_cps: float = 0.0
    avg_duration: float = 0.0
    total_segments: int = 0
    segments_with_speaker: int = 0
    quality_score: float = 0.0
    issues: List[str] = field(default_factory=list)
    
    def calculate_score(self) -> float:
        """Calculate overall quality score (0-100)."""
        score = 100.0
        
        # Penalize high CPS
        if self.avg_cps > 20:
            score -= min(20, (self.avg_cps - 20) * 5)
        if self.max_cps > 25:
            score -= min(10, (self.max_cps - 25) * 2)
        
        # Penalize very short or long durations
        if self.avg_duration < 0.5:
            score -= 10
        elif self.avg_duration > 7:
            score -= 10
        
        # Bonus for speaker identification
        if self.total_segments > 0:
            speaker_ratio = self.segments_with_speaker / self.total_segments
            score += min(10, speaker_ratio * 10)
        
        # Penalize for issues
        score -= len(self.issues) * 2
        
        self.quality_score = max(0, min(100, score))
        return self.quality_score


class VideoProcessor(ABC):
    """Abstract base class for video processors."""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.logger = logging.getLogger(self.__class__.__name__)
    
    @abstractmethod
    def process(self, video_info: VideoInfo) -> ProcessingResult:
        """Process a video and return the result."""
        pass
    
    def validate_config(self) -> bool:
        """Validate processor configuration."""
        return True


class Pipeline:
    """Processing pipeline that coordinates multiple processors."""
    
    def __init__(self, processors: List[VideoProcessor]):
        self.processors = processors
        self.logger = logging.getLogger(self.__class__.__name__)
    
    def process(self, video_info: VideoInfo) -> ProcessingResult:
        """Process video through all pipeline stages."""
        result = ProcessingResult(
            video_id=video_info.id,
            status=ProcessingStatus.PENDING
        )
        
        try:
            for processor in self.processors:
                self.logger.info(f"Running {processor.__class__.__name__} for {video_info.title}")
                result = processor.process(video_info)
                
                if result.is_failure:
                    self.logger.error(f"Pipeline failed at {processor.__class__.__name__}: {result.error}")
                    break
                    
        except Exception as e:
            self.logger.error(f"Pipeline error: {e}")
            result.status = ProcessingStatus.FAILED
            result.error = str(e)
        
        return result


class StateObserver(ABC):
    """Observer interface for state changes."""
    
    @abstractmethod
    def on_state_change(self, video_id: str, old_status: ProcessingStatus, 
                       new_status: ProcessingStatus, data: Optional[Dict] = None):
        """Called when video processing state changes."""
        pass


class ProgressTracker(StateObserver):
    """Tracks processing progress and statistics."""
    
    def __init__(self):
        self.start_times: Dict[str, datetime] = {}
        self.completion_times: Dict[str, datetime] = {}
        self.statistics = {
            'total': 0,
            'completed': 0,
            'failed': 0,
            'skipped': 0,
            'total_duration': 0.0
        }
    
    def on_state_change(self, video_id: str, old_status: ProcessingStatus, 
                       new_status: ProcessingStatus, data: Optional[Dict] = None):
        """Update progress tracking."""
        if old_status == ProcessingStatus.PENDING and new_status == ProcessingStatus.DOWNLOADING:
            self.start_times[video_id] = datetime.now()
            self.statistics['total'] += 1
        
        elif new_status == ProcessingStatus.COMPLETED:
            self.completion_times[video_id] = datetime.now()
            self.statistics['completed'] += 1
            
            if video_id in self.start_times:
                duration = (self.completion_times[video_id] - self.start_times[video_id]).total_seconds()
                self.statistics['total_duration'] += duration
        
        elif new_status == ProcessingStatus.FAILED:
            self.statistics['failed'] += 1
        
        elif new_status == ProcessingStatus.SKIPPED:
            self.statistics['skipped'] += 1
    
    def get_average_processing_time(self) -> float:
        """Get average processing time per video."""
        if self.statistics['completed'] > 0:
            return self.statistics['total_duration'] / self.statistics['completed']
        return 0.0
    
    def estimate_time_remaining(self, remaining_videos: int) -> float:
        """Estimate time remaining based on average."""
        avg_time = self.get_average_processing_time()
        return avg_time * remaining_videos if avg_time > 0 else 0.0


class CostTracker:
    """Tracks API usage and costs."""
    
    def __init__(self):
        self.tokens_used = {
            'total': 0,
            'cheap_model': 0,
            'expensive_model': 0
        }
        self.costs = {
            'cheap_model_rate': 0.00002,  # $0.02 per 1M tokens
            'expensive_model_rate': 0.0001,  # $0.10 per 1M tokens
            'total_cost_usd': 0.0
        }
    
    def add_usage(self, tokens: int, model_type: str = 'expensive'):
        """Add token usage."""
        self.tokens_used['total'] += tokens
        
        if model_type == 'cheap':
            self.tokens_used['cheap_model'] += tokens
            self.costs['total_cost_usd'] += (tokens / 1_000_000) * self.costs['cheap_model_rate']
        else:
            self.tokens_used['expensive_model'] += tokens
            self.costs['total_cost_usd'] += (tokens / 1_000_000) * self.costs['expensive_model_rate']
    
    def get_cost_summary(self) -> Dict[str, Any]:
        """Get cost summary."""
        return {
            'tokens': self.tokens_used,
            'cost_usd': round(self.costs['total_cost_usd'], 4),
            'savings_ratio': self.tokens_used['cheap_model'] / self.tokens_used['total'] 
                           if self.tokens_used['total'] > 0 else 0
        }


class ConfigurationManager:
    """Manages application configuration."""
    
    def __init__(self, config_dict: Dict[str, Any]):
        self.config = config_dict
        self._validate_config()
    
    def _validate_config(self):
        """Validate configuration."""
        required_keys = ['MISTRAL_API_KEY', 'OUTPUT_DIR']
        
        for key in required_keys:
            if key not in self.config or not self.config[key]:
                raise ValueError(f"Missing required configuration: {key}")
    
    def get(self, key: str, default: Any = None) -> Any:
        """Get configuration value."""
        return self.config.get(key, default)
    
    def set(self, key: str, value: Any):
        """Set configuration value."""
        self.config[key] = value
    
    def get_output_paths(self) -> Dict[str, Path]:
        """Get all output paths."""
        base_dir = Path(self.config['OUTPUT_DIR'])
        return {
            'base': base_dir,
            'audio': base_dir / 'audio',
            'subtitles': base_dir / 'subtitles_fr',
            'logs': Path(self.config.get('LOG_DIR', base_dir / 'logs')),
            'state': Path(self.config.get('STATE_FILE', 'processing_state.json'))
        }


class SubtitleFormatter(ABC):
    """Abstract base class for subtitle formatters."""
    
    @abstractmethod
    def format(self, segments: List[SubtitleSegment]) -> str:
        """Format segments into subtitle file content."""
        pass


class SRTFormatter(SubtitleFormatter):
    """Formats subtitles in SRT format."""
    
    def format(self, segments: List[SubtitleSegment]) -> str:
        """Format segments as SRT."""
        lines = []
        
        for i, segment in enumerate(segments, 1):
            start_time, end_time = segment.format_srt_timing()
            
            lines.append(str(i))
            lines.append(f"{start_time} --> {end_time}")
            lines.append(segment.text)
            lines.append("")  # Empty line between subtitles
        
        return "\n".join(lines)


class VTTFormatter(SubtitleFormatter):
    """Formats subtitles in WebVTT format."""
    
    def format(self, segments: List[SubtitleSegment]) -> str:
        """Format segments as WebVTT."""
        lines = ["WEBVTT", ""]
        
        for i, segment in enumerate(segments, 1):
            start_time, end_time = segment.format_srt_timing()
            # VTT uses dots instead of commas
            start_time = start_time.replace(',', '.')
            end_time = end_time.replace(',', '.')
            
            lines.append(f"{start_time} --> {end_time}")
            lines.append(segment.text)
            lines.append("")
        
        return "\n".join(lines)
