"""测试 video_utils.py 中的功能"""

import tempfile
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from videocaptioner.core.utils.video_utils import replace_audio_track


class TestReplaceAudioTrack:
    """测试 replace_audio_track 函数"""

    @patch("videocaptioner.core.utils.video_utils.get_video_info")
    @patch("videocaptioner.core.utils.video_utils.subprocess.Popen")
    def test_basic_replacement(self, mock_popen, mock_get_video_info):
        """测试基础音轨替换功能"""
        with tempfile.TemporaryDirectory() as tmpdir:
            # 创建临时文件
            video_path = Path(tmpdir) / "test_video.mp4"
            audio_path = Path(tmpdir) / "test_audio.mp3"
            expected_output = Path(tmpdir) / "test_video_tts_audio.mp4"
            video_path.touch()
            audio_path.touch()

            # 模拟视频信息
            mock_video_info = Mock()
            mock_video_info.duration_seconds = 60.0
            mock_video_info.width = 1920
            mock_video_info.height = 1080
            mock_video_info.video_codec = "h264"
            mock_video_info.audio_codec = "aac"
            mock_video_info.audio_streams = [Mock()]
            mock_get_video_info.return_value = mock_video_info

            # 模拟 FFmpeg 进程
            mock_process = Mock()
            mock_process.poll.return_value = None
            mock_process.stderr.readline.side_effect = [
                "Duration: 00:01:00.00, start: 0.000000, bitrate: 1000 kb/s",
                "time=00:00:30.00",
                "time=00:00:60.00",
                "",  # 结束
            ]
            mock_process.wait.return_value = 0
            mock_popen.return_value = mock_process

            # 在 FFmpeg 进程结束后创建输出文件
            def side_effect(*args, **kwargs):
                expected_output.touch()
                return mock_process

            mock_popen.side_effect = side_effect

            # 调用函数
            success, output_path = replace_audio_track(
                str(video_path),
                str(audio_path)
            )

            # 验证结果
            assert success is True
            assert output_path == str(expected_output)
            assert mock_popen.called

            # 验证 FFmpeg 命令包含必要参数
            args, kwargs = mock_popen.call_args
            cmd = args[0]
            assert "ffmpeg" in cmd
            assert "-c:v" in cmd
            assert "copy" in cmd  # 视频流复制
            assert "-map" in cmd  # 流映射

    @patch("videocaptioner.core.utils.video_utils.get_video_info")
    @patch("videocaptioner.core.utils.video_utils.subprocess.Popen")
    def test_custom_output_path(self, mock_popen, mock_get_video_info):
        """测试自定义输出路径"""
        with tempfile.TemporaryDirectory() as tmpdir:
            video_path = Path(tmpdir) / "test_video.mp4"
            audio_path = Path(tmpdir) / "test_audio.mp3"
            custom_output = Path(tmpdir) / "custom_output.mp4"
            video_path.touch()
            audio_path.touch()

            # 模拟
            mock_video_info = Mock()
            mock_video_info.duration_seconds = 60.0
            mock_video_info.width = 1920
            mock_video_info.height = 1080
            mock_video_info.audio_streams = [Mock()]
            mock_get_video_info.return_value = mock_video_info

            mock_process = Mock()
            mock_process.poll.return_value = None
            mock_process.stderr.readline.return_value = ""
            mock_process.wait.return_value = 0
            mock_popen.return_value = mock_process

            # 模拟创建输出文件
            def side_effect(*args, **kwargs):
                custom_output.touch()
                return mock_process

            mock_popen.side_effect = side_effect

            # 调用
            success, output_path = replace_audio_track(
                str(video_path),
                str(audio_path),
                output_path=str(custom_output)
            )

            assert success is True
            assert output_path == str(custom_output)

    @patch("videocaptioner.core.utils.video_utils.get_video_info")
    @patch("videocaptioner.core.utils.video_utils.subprocess.Popen")
    def test_progress_callback(self, mock_popen, mock_get_video_info):
        """测试进度回调"""
        with tempfile.TemporaryDirectory() as tmpdir:
            video_path = Path(tmpdir) / "test_video.mp4"
            audio_path = Path(tmpdir) / "test_audio.mp3"
            expected_output = Path(tmpdir) / "test_video_tts_audio.mp4"
            video_path.touch()
            audio_path.touch()

            # 模拟
            mock_video_info = Mock()
            mock_video_info.duration_seconds = 60.0
            mock_video_info.width = 1920
            mock_video_info.height = 1080
            mock_video_info.audio_streams = [Mock()]
            mock_get_video_info.return_value = mock_video_info

            mock_process = Mock()
            mock_process.poll.return_value = None
            mock_process.stderr.readline.side_effect = [
                "Duration: 00:01:00.00",
                "time=00:00:30.00",
                "time=00:00:60.00",
                "",
            ]
            mock_process.wait.return_value = 0
            mock_popen.return_value = mock_process

            # 模拟创建输出文件
            def side_effect(*args, **kwargs):
                expected_output.touch()
                return mock_process

            mock_popen.side_effect = side_effect

            # 收集回调
            progress_updates = []
            def callback(progress, message):
                progress_updates.append((progress, message))

            # 调用
            replace_audio_track(
                str(video_path),
                str(audio_path),
                progress_callback=callback
            )

            # 验证
            assert len(progress_updates) > 0
            # 应该有进度更新和完成消息
            assert any("正在替换音轨" in msg for _, msg in progress_updates)
            assert any("替换完成" in msg for _, msg in progress_updates)

    def test_video_file_not_found(self):
        """测试视频文件不存在的情况"""
        with tempfile.TemporaryDirectory() as tmpdir:
            audio_path = Path(tmpdir) / "test_audio.mp3"
            audio_path.touch()

            with pytest.raises(FileNotFoundError) as exc_info:
                replace_audio_track(
                    "nonexistent_video.mp4",
                    str(audio_path)
                )

            assert "视频文件不存在" in str(exc_info.value)

    def test_audio_file_not_found(self):
        """测试音频文件不存在的情况"""
        with tempfile.TemporaryDirectory() as tmpdir:
            video_path = Path(tmpdir) / "test_video.mp4"
            video_path.touch()

            with pytest.raises(FileNotFoundError) as exc_info:
                replace_audio_track(
                    str(video_path),
                    "nonexistent_audio.mp3"
                )

            assert "音频文件不存在" in str(exc_info.value)

    @patch("videocaptioner.core.utils.video_utils.get_video_info")
    @patch("videocaptioner.core.utils.video_utils.subprocess.Popen")
    def test_ffmpeg_failure(self, mock_popen, mock_get_video_info):
        """测试 FFmpeg 执行失败"""
        with tempfile.TemporaryDirectory() as tmpdir:
            video_path = Path(tmpdir) / "test_video.mp4"
            audio_path = Path(tmpdir) / "test_audio.mp3"
            video_path.touch()
            audio_path.touch()

            # 模拟
            mock_video_info = Mock()
            mock_video_info.duration_seconds = 60.0
            mock_video_info.width = 1920
            mock_video_info.height = 1080
            mock_video_info.audio_streams = [Mock()]
            mock_get_video_info.return_value = mock_video_info

            mock_process = Mock()
            mock_process.poll.return_value = None
            mock_process.stderr.readline.return_value = ""
            mock_process.stderr.read.return_value = "Error: Something went wrong"
            mock_process.wait.return_value = 1  # 失败返回码
            mock_popen.return_value = mock_process

            # 应该抛出异常
            with pytest.raises(Exception) as exc_info:
                replace_audio_track(
                    str(video_path),
                    str(audio_path)
                )

            assert "FFmpeg 返回码" in str(exc_info.value)

    @patch("videocaptioner.core.utils.video_utils.get_video_info")
    @patch("videocaptioner.core.utils.video_utils.subprocess.Popen")
    def test_output_validation(self, mock_popen, mock_get_video_info):
        """测试输出文件验证"""
        with tempfile.TemporaryDirectory() as tmpdir:
            video_path = Path(tmpdir) / "test_video.mp4"
            audio_path = Path(tmpdir) / "test_audio.mp3"
            output_path = Path(tmpdir) / "output.mp4"
            video_path.touch()
            audio_path.touch()

            # 模拟第一个 get_video_info（输入视频）
            mock_input_info = Mock()
            mock_input_info.duration_seconds = 60.0
            mock_input_info.width = 1920
            mock_input_info.height = 1080
            mock_input_info.audio_streams = [Mock()]

            # 模拟第二个 get_video_info（输出文件，但返回无音频流）
            mock_output_info = Mock()
            mock_output_info.duration_seconds = 60.0
            mock_output_info.width = 1920
            mock_output_info.height = 1080
            mock_output_info.audio_streams = []  # 无音频流

            mock_get_video_info.side_effect = [mock_input_info, mock_output_info]

            mock_process = Mock()
            mock_process.poll.return_value = None
            mock_process.stderr.readline.return_value = ""
            mock_process.wait.return_value = 0
            mock_popen.return_value = mock_process

            # 模拟创建输出文件
            def side_effect(*args, **kwargs):
                output_path.touch()
                return mock_process

            mock_popen.side_effect = side_effect

            # 调用函数，应该返回 False 因为无音频流
            success, path = replace_audio_track(
                str(video_path),
                str(audio_path),
                output_path=str(output_path)
            )

            assert success is False
