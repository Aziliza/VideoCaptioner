from videocaptioner.core.utils.tts_utils import (
    subtitle_to_speech,
    merge_audio_by_subtitle,
)

# 1. 字幕转语音
success, audio_files = subtitle_to_speech(
    srt_path=r"work-dir\The Most Underrated Layer Inside Every AI Model\subtitle\The Most Underrated Layer Inside Every AI Model-仅译文.srt",
    output_dir=r"work-dir\The Most Underrated Layer Inside Every AI Model\tts",
    voice="冰糖"
)

# 2. 合并音频
success, merged_path = merge_audio_by_subtitle(
    audio_dir=r"work-dir\The Most Underrated Layer Inside Every AI Model\tts",
    srt_path=r"work-dir\The Most Underrated Layer Inside Every AI Model\subtitle\The Most Underrated Layer Inside Every AI Model-仅译文.srt"
)