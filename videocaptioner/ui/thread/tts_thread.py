import datetime
from pathlib import Path
from typing import List

from PyQt5.QtCore import QThread, pyqtSignal

from videocaptioner.core.entities import TTSTask
from videocaptioner.core.utils.logger import setup_logger
from videocaptioner.core.utils.tts_utils import merge_audio_by_subtitle, subtitle_to_speech
from videocaptioner.core.utils.video_utils import replace_audio_track

logger = setup_logger("tts_thread")


class TTSThread(QThread):
    """TTS 配音处理线程"""

    progress = pyqtSignal(int, str)
    finished = pyqtSignal(TTSTask)
    error = pyqtSignal(str)

    def __init__(self, task: TTSTask):
        super().__init__()
        self.task = task
        self.has_error = False

    def run(self):
        try:
            self.task.started_at = datetime.datetime.now()
            if self.task.tts_config:
                logger.info(f"\n{self.task.tts_config.print_config()}")

            subtitle_path = Path(self.task.subtitle_path)
            video_path = Path(self.task.video_path)

            if not subtitle_path.exists():
                self.error.emit(f"字幕文件不存在: {self.task.subtitle_path}")
                return

            # 1. 确定 TTS 输出目录
            if self.task.tts_output_dir:
                tts_output_dir = Path(self.task.tts_output_dir)
            else:
                tts_output_dir = video_path.parent / "tts"
            tts_output_dir.mkdir(parents=True, exist_ok=True)
            self.task.tts_output_dir = str(tts_output_dir)
            self.progress.emit(10, self.tr("开始文本转语音"))

            # 2. 文本转语音生成音频片段
            voice_type = "冰糖"
            use_cache = True
            if self.task.tts_config:
                voice_type = self.task.tts_config.voice_type
                use_cache = self.task.tts_config.use_cache

            success, audio_files = subtitle_to_speech(
                str(subtitle_path),
                str(tts_output_dir),
                voice=voice_type,
                show_progress_bar=False,
                use_cache=use_cache,
            )

            if not success:
                self.error.emit(self.tr("文本转语音失败"))
                return

            self.progress.emit(50, self.tr("音频片段生成完成，开始合并"))

            # 3. 合并音频片段
            merged_audio_path = tts_output_dir / "merged_audio.mp3"
            self.task.merged_audio_path = str(merged_audio_path)

            success, merged_path = merge_audio_by_subtitle(
                str(tts_output_dir),
                str(subtitle_path),
                str(merged_audio_path),
            )

            if not success:
                self.error.emit(self.tr("音频合并失败"))
                return

            self.progress.emit(80, self.tr("音频合并完成，开始替换音轨"))

            # 4. 音轨替换
            final_output_path = video_path.parent / f"【TTS配音】{video_path.stem}.mp4"
            self.task.final_output_path = str(final_output_path)

            success, output_path = replace_audio_track(
                str(video_path),
                str(merged_path),
                str(final_output_path),
            )

            if not success:
                self.error.emit(self.tr("音轨替换失败"))
                return

            self.task.completed_at = datetime.datetime.now()
            self.progress.emit(100, self.tr("TTS配音完成"))
            logger.info(f"TTS 处理完成: {output_path}")
            self.finished.emit(self.task)

        except Exception as e:
            logger.exception(f"TTS处理失败: {str(e)}")
            self.error.emit(f"TTS处理失败: {str(e)}")
