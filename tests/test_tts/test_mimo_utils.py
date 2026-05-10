"""Mimo TTS 和 TTS 工具模块测试"""

import tempfile
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from videocaptioner.core.asr.asr_data import ASRDataSeg
from videocaptioner.core.tts import MimoTTS, TTSConfig, TTSDataSeg
from videocaptioner.core.utils.tts_utils import (
    _clear_cache,
    _get_cache_key,
    get_subtitle_audio_mapping,
    merge_audio_by_subtitle,
    subtitle_to_speech,
)


class TestMimoTTS:
    """测试 MimoTTS 类"""

    def test_init_success(self):
        """测试成功初始化"""
        config = TTSConfig(
            model="mimo-v2.5-tts",
            api_key="test-key",
            base_url="https://api.xiaomimimo.com/v1",
            voice="冰糖",
        )
        tts = MimoTTS(config)
        assert tts.config.voice == "冰糖"

    def test_init_default_voice(self):
        """测试默认音色"""
        config = TTSConfig(
            model="mimo-v2.5-tts",
            api_key="test-key",
            base_url="https://api.xiaomimimo.com/v1",
            voice=None,
        )
        tts = MimoTTS(config)
        assert tts.config.voice == "冰糖"

    def test_init_default_base_url(self):
        """测试默认 base_url"""
        config = TTSConfig(
            model="mimo-v2.5-tts",
            api_key="test-key",
            base_url=None,
        )
        tts = MimoTTS(config)
        assert tts.config.base_url == "https://api.xiaomimimo.com/v1"

    def test_init_missing_api_key(self):
        """测试缺少 API key"""
        config = TTSConfig(
            model="mimo-v2.5-tts",
            api_key="",
            base_url="https://api.xiaomimimo.com/v1",
        )
        with pytest.raises(ValueError, match="API key is required"):
            MimoTTS(config)

    def test_get_available_voices(self):
        """测试获取可用音色列表"""
        voices = MimoTTS.get_available_voices()
        assert "冰糖" in voices
        assert "茉莉" in voices
        assert "苏打" in voices
        assert "白桦" in voices

    def test_get_prompt_templates(self):
        """测试获取提示词模板"""
        templates = MimoTTS.get_prompt_templates()
        assert "natural" in templates
        assert "excited" in templates

    @patch("videocaptioner.core.tts.mimo.OpenAI")
    def test_synthesize_success(self, mock_openai_class):
        """测试成功合成"""
        config = TTSConfig(
            model="mimo-v2.5-tts",
            api_key="test-key",
            base_url="https://api.xiaomimimo.com/v1",
            voice="冰糖",
        )

        # 模拟 OpenAI 客户端和响应
        mock_client = Mock()
        mock_completion = Mock()
        mock_message = Mock()
        mock_audio = Mock()

        # 模拟 base64 编码的音频数据
        import base64
        mock_audio_data = base64.b64encode(b"fake audio data")
        mock_audio.data = mock_audio_data
        mock_message.audio = mock_audio
        mock_choice = Mock()
        mock_choice.message = mock_message
        mock_completion.choices = [mock_choice]

        mock_client.chat.completions.create.return_value = mock_completion
        mock_openai_class.return_value = mock_client

        tts = MimoTTS(config)

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "test.wav"
            segment = TTSDataSeg(text="测试文本")

            tts._synthesize(segment, str(output_path))

            # 验证 API 调用
            mock_client.chat.completions.create.assert_called_once()
            call_args = mock_client.chat.completions.create.call_args
            assert call_args[1]["model"] == "mimo-v2.5-tts"
            assert call_args[1]["audio"]["voice"] == "冰糖"

            # 验证文件已创建
            assert output_path.exists()
            assert output_path.read_bytes() == b"fake audio data"

            # 验证 segment 更新
            assert segment.audio_path == str(output_path)
            assert segment.voice == "冰糖"


class TestSubtitleToSpeech:
    """测试 subtitle_to_speech 函数"""

    def test_file_not_found(self):
        """测试字幕文件不存在"""
        with tempfile.TemporaryDirectory() as tmpdir:
            with pytest.raises(FileNotFoundError):
                subtitle_to_speech(
                    str(Path(tmpdir) / "nonexistent.srt"),
                    tmpdir,
                )

    @patch("videocaptioner.core.utils.tts_utils.MimoTTS")
    @patch("videocaptioner.core.utils.tts_utils.ASRData")
    def test_empty_subtitle(self, mock_asr_data, mock_mimo_tts):
        """测试空字幕"""
        with tempfile.TemporaryDirectory() as tmpdir:
            # 创建一个空的 SRT 文件
            srt_path = Path(tmpdir) / "test.srt"
            srt_path.write_text("")

            # 模拟 ASRData 返回空 segments
            mock_instance = Mock()
            mock_instance.segments = []
            mock_asr_data.from_subtitle_file.return_value = mock_instance

            success, audio_files = subtitle_to_speech(str(srt_path), tmpdir)
            assert success
            assert len(audio_files) == 0

    @patch("videocaptioner.core.utils.tts_utils.MimoTTS")
    @patch("videocaptioner.core.utils.tts_utils.ASRData")
    @patch("videocaptioner.core.utils.tts_utils.AudioSegment")
    def test_progress_callback(self, mock_audio_segment, mock_asr_data, mock_mimo_tts):
        """测试进度回调"""
        with tempfile.TemporaryDirectory() as tmpdir:
            # 创建测试字幕
            srt_path = Path(tmpdir) / "test.srt"
            srt_content = """1
00:00:00,000 --> 00:00:03,000
第一句

2
00:00:03,000 --> 00:00:06,000
第二句
"""
            srt_path.write_text(srt_content)

            # 模拟 ASRData
            seg1 = ASRDataSeg(text="第一句", start_time=0, end_time=3000)
            seg2 = ASRDataSeg(text="第二句", start_time=3000, end_time=6000)
            mock_asr_instance = Mock()
            mock_asr_instance.segments = [seg1, seg2]
            mock_asr_data.from_subtitle_file.return_value = mock_asr_instance

            # 模拟 MimoTTS
            mock_tts_instance = Mock()
            mock_mimo_tts.return_value = mock_tts_instance

            # 模拟 AudioSegment
            mock_audio = Mock()
            mock_audio_segment.from_wav.return_value = mock_audio
            mock_audio.export = Mock()

            # 收集进度回调
            progress_calls = []

            def callback(progress, message):
                progress_calls.append((progress, message))

            success, audio_files = subtitle_to_speech(
                str(srt_path),
                tmpdir,
                progress_callback=callback,
            )

            # 验证有进度回调
            assert len(progress_calls) > 0
            # 最后应该是 100%
            assert any(p[0] == 100 for p in progress_calls)


class TestMergeAudioBySubtitle:
    """测试 merge_audio_by_subtitle 函数"""

    def test_subtitle_file_not_found(self):
        """测试字幕文件不存在"""
        with tempfile.TemporaryDirectory() as tmpdir:
            with pytest.raises(FileNotFoundError):
                merge_audio_by_subtitle(
                    tmpdir,
                    str(Path(tmpdir) / "nonexistent.srt"),
                )

    def test_audio_dir_not_found(self):
        """测试音频目录不存在"""
        with tempfile.TemporaryDirectory() as tmpdir:
            # 创建字幕文件
            srt_path = Path(tmpdir) / "test.srt"
            srt_path.write_text("")

            with pytest.raises(FileNotFoundError):
                merge_audio_by_subtitle(
                    str(Path(tmpdir) / "nonexistent_dir"),
                    str(srt_path),
                )

    @patch("videocaptioner.core.utils.tts_utils.ASRData")
    @patch("videocaptioner.core.utils.tts_utils.AudioSegment")
    def test_merge_success(self, mock_audio_segment, mock_asr_data):
        """测试成功合并"""
        with tempfile.TemporaryDirectory() as tmpdir:
            # 创建字幕文件
            srt_path = Path(tmpdir) / "test.srt"
            srt_content = """1
00:00:00,000 --> 00:00:03,000
第一句

2
00:00:03,500 --> 00:00:07,000
第二句
"""
            srt_path.write_text(srt_content)

            # 创建模拟音频文件
            audio_dir = Path(tmpdir) / "audio"
            audio_dir.mkdir()

            # 模拟 ASRData
            seg1 = ASRDataSeg(text="第一句", start_time=0, end_time=3000)
            seg2 = ASRDataSeg(text="第二句", start_time=3500, end_time=7000)
            mock_asr_instance = Mock()
            mock_asr_instance.segments = [seg1, seg2]
            mock_asr_data.from_subtitle_file.return_value = mock_asr_instance

            # 模拟 AudioSegment
            mock_silent = Mock()
            mock_silent.__len__ = Mock(return_value=7000)
            mock_silent.overlay = Mock(return_value=mock_silent)

            # 模拟 export 方法真正创建文件
            def mock_export(file_path, format):
                Path(file_path).write_bytes(b"fake merged audio")

            mock_silent.export = Mock(side_effect=mock_export)

            mock_audio = Mock()
            mock_audio.__len__ = Mock(return_value=2000)
            mock_audio.__getitem__ = Mock(return_value=mock_audio)

            mock_audio_segment.silent.return_value = mock_silent
            mock_audio_segment.from_mp3.return_value = mock_audio

            # 创建空的音频文件（模拟存在）
            (audio_dir / "audio_1.mp3").write_bytes(b"")
            (audio_dir / "audio_2.mp3").write_bytes(b"")

            success, output_path = merge_audio_by_subtitle(
                str(audio_dir),
                str(srt_path),
            )

            assert success
            assert Path(output_path).exists()
            mock_silent.export.assert_called_once()


class TestGetSubtitleAudioMapping:
    """测试 get_subtitle_audio_mapping 函数"""

    @patch("videocaptioner.core.utils.tts_utils.ASRData")
    def test_get_mapping(self, mock_asr_data):
        """测试获取映射"""
        with tempfile.TemporaryDirectory() as tmpdir:
            # 创建字幕文件
            srt_path = Path(tmpdir) / "test.srt"
            srt_path.write_text("")

            # 创建音频文件
            audio_dir = Path(tmpdir) / "audio"
            audio_dir.mkdir()
            (audio_dir / "audio_1.mp3").write_bytes(b"")
            (audio_dir / "audio_2.mp3").write_bytes(b"")

            # 模拟 ASRData
            seg1 = ASRDataSeg(text="第一句", start_time=0, end_time=3000)
            seg2 = ASRDataSeg(text="第二句", start_time=3000, end_time=6000)
            mock_asr_instance = Mock()
            mock_asr_instance.segments = [seg1, seg2]
            mock_asr_data.from_subtitle_file.return_value = mock_asr_instance

            mapping = get_subtitle_audio_mapping(str(audio_dir), str(srt_path))

            assert len(mapping) == 2
            assert mapping[0][0] == 1
            assert mapping[0][1].name == "audio_1.mp3"
            assert mapping[1][0] == 2
            assert mapping[1][1].name == "audio_2.mp3"


class TestCacheMechanism:
    """测试缓存机制"""

    def setup_method(self):
        """每个测试前清空缓存"""
        _clear_cache()

    def test_cache_key_generation(self):
        """测试缓存键生成"""
        text1 = "你好世界"
        text2 = "你好世界"
        text3 = "不同的文本"

        key1 = _get_cache_key(text1, "冰糖")
        key2 = _get_cache_key(text2, "冰糖")
        key3 = _get_cache_key(text3, "冰糖")
        key4 = _get_cache_key(text1, "茉莉")

        # 相同文本和音色应该有相同的键
        assert key1 == key2
        # 不同文本应该有不同的键
        assert key1 != key3
        # 不同音色应该有不同的键
        assert key1 != key4

    def test_cache_key_hash(self):
        """测试缓存键使用哈希"""
        long_text = "这是一段非常长的文本" * 100
        key = _get_cache_key(long_text, "冰糖")

        # 文本哈希应该是固定长度的字符串
        assert len(key[0]) == 32  # MD5 哈希长度

    @patch("videocaptioner.core.utils.tts_utils.ASRData")
    @patch("videocaptioner.core.utils.tts_utils.MimoTTS")
    @patch("videocaptioner.core.utils.tts_utils.AudioSegment")
    def test_cache_works(self, mock_audio_segment, mock_mimo_tts, mock_asr_data):
        """测试缓存机制正常工作"""
        with tempfile.TemporaryDirectory() as tmpdir:
            # 创建字幕文件（包含重复内容）
            srt_path = Path(tmpdir) / "test.srt"
            srt_content = """1
00:00:00,000 --> 00:00:03,000
重复内容

2
00:00:03,000 --> 00:00:06,000
重复内容

3
00:00:06,000 --> 00:00:09,000
唯一内容
"""
            srt_path.write_text(srt_content)

            # 模拟 ASRData
            seg1 = ASRDataSeg(text="重复内容", start_time=0, end_time=3000)
            seg2 = ASRDataSeg(text="重复内容", start_time=3000, end_time=6000)
            seg3 = ASRDataSeg(text="唯一内容", start_time=6000, end_time=9000)
            mock_asr_instance = Mock()
            mock_asr_instance.segments = [seg1, seg2, seg3]
            mock_asr_data.from_subtitle_file.return_value = mock_asr_instance

            # 模拟 TTS
            mock_tts_instance = Mock()
            mock_mimo_tts.return_value = mock_tts_instance

            # 模拟 AudioSegment
            mock_audio = Mock()
            mock_audio.__len__ = Mock(return_value=2000)

            # 让 export 实际创建文件
            def mock_export(file_path, format):
                Path(file_path).write_bytes(b"fake audio")

            mock_audio.export = Mock(side_effect=mock_export)
            mock_audio_segment.from_wav.return_value = mock_audio
            mock_audio_segment.from_mp3.return_value = mock_audio

            # 第一次调用（无初始缓存）
            success, audio_files1 = subtitle_to_speech(
                str(srt_path),
                str(Path(tmpdir) / "output1"),
                use_cache=True,
                show_progress_bar=False,
            )

            assert success
            assert len(audio_files1) == 3
            # 第一次应该调用 2 次 API（因为有两个相同的"重复内容"，第二次从缓存）
            assert mock_tts_instance._synthesize.call_count == 2

            # 清空 mock 调用记录和全局缓存
            mock_tts_instance._synthesize.reset_mock()
            _clear_cache()

            # 现在让我们分别测试两次不同的调用
            # 第一次调用（在不同目录）
            success, audio_files2 = subtitle_to_speech(
                str(srt_path),
                str(Path(tmpdir) / "output2"),
                use_cache=True,
                show_progress_bar=False,
            )

            assert success
            # 这次应该调用 2 次 API（内存缓存已清空，但文件缓存还在）

            # 现在检查文件缓存是否存在
            cache_dir = Path(tmpdir) / "output2" / ".cache"
            assert cache_dir.exists()
            # 应该有两个缓存文件（"重复内容"和"唯一内容"）
            cache_files = list(cache_dir.glob("*.mp3"))
            assert len(cache_files) == 2


class TestProgressBar:
    """测试进度条功能"""

    @patch("videocaptioner.core.utils.tts_utils.ASRData")
    @patch("videocaptioner.core.utils.tts_utils.MimoTTS")
    @patch("videocaptioner.core.utils.tts_utils.AudioSegment")
    @patch("sys.stdout")
    def test_progress_bar_output(self, mock_stdout, mock_audio_segment, mock_mimo_tts, mock_asr_data):
        """测试进度条输出"""
        with tempfile.TemporaryDirectory() as tmpdir:
            # 创建字幕文件
            srt_path = Path(tmpdir) / "test.srt"
            srt_content = """1
00:00:00,000 --> 00:00:03,000
测试内容1

2
00:00:03,000 --> 00:00:06,000
测试内容2
"""
            srt_path.write_text(srt_content)

            # 模拟 ASRData
            seg1 = ASRDataSeg(text="测试内容1", start_time=0, end_time=3000)
            seg2 = ASRDataSeg(text="测试内容2", start_time=3000, end_time=6000)
            mock_asr_instance = Mock()
            mock_asr_instance.segments = [seg1, seg2]
            mock_asr_data.from_subtitle_file.return_value = mock_asr_instance

            # 模拟 TTS
            mock_tts_instance = Mock()
            mock_mimo_tts.return_value = mock_tts_instance

            # 模拟 AudioSegment
            mock_audio = Mock()
            mock_audio.__len__ = Mock(return_value=2000)
            mock_audio_segment.from_wav.return_value = mock_audio

            # 调用并显示进度条
            success, audio_files = subtitle_to_speech(
                str(srt_path),
                str(Path(tmpdir) / "output"),
                use_cache=False,
                show_progress_bar=True,
            )

            assert success
            # 检查 stdout 被调用（进度条输出）
            assert mock_stdout.write.called

    @patch("videocaptioner.core.utils.tts_utils.ASRData")
    @patch("videocaptioner.core.utils.tts_utils.MimoTTS")
    @patch("videocaptioner.core.utils.tts_utils.AudioSegment")
    def test_progress_callback(self, mock_audio_segment, mock_mimo_tts, mock_asr_data):
        """测试进度回调"""
        with tempfile.TemporaryDirectory() as tmpdir:
            # 创建字幕文件
            srt_path = Path(tmpdir) / "test.srt"
            srt_content = """1
00:00:00,000 --> 00:00:03,000
测试内容
"""
            srt_path.write_text(srt_content)

            # 模拟 ASRData
            seg1 = ASRDataSeg(text="测试内容", start_time=0, end_time=3000)
            mock_asr_instance = Mock()
            mock_asr_instance.segments = [seg1]
            mock_asr_data.from_subtitle_file.return_value = mock_asr_instance

            # 模拟 TTS
            mock_tts_instance = Mock()
            mock_mimo_tts.return_value = mock_tts_instance

            # 模拟 AudioSegment
            mock_audio = Mock()
            mock_audio.__len__ = Mock(return_value=2000)
            mock_audio_segment.from_wav.return_value = mock_audio

            # 收集进度回调
            progress_updates = []

            def callback(progress, message):
                progress_updates.append((progress, message))

            # 调用
            success, audio_files = subtitle_to_speech(
                str(srt_path),
                str(Path(tmpdir) / "output"),
                use_cache=False,
                show_progress_bar=False,
                progress_callback=callback,
            )

            assert success
            # 检查有进度回调
            assert len(progress_updates) > 0
            # 检查最后一次回调是 100%
            assert progress_updates[-1][0] == 100


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
