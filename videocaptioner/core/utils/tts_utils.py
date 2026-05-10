"""TTS 工具模块

提供字幕转语音和音频合并功能
"""

import hashlib
import sys
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from pydub import AudioSegment

from videocaptioner.core.asr.asr_data import ASRData
from videocaptioner.core.tts import MimoTTS, TTSConfig, TTSData, TTSDataSeg
from videocaptioner.core.utils.logger import setup_logger

logger = setup_logger("tts_utils")


# 全局缓存，用于存储已生成的语音内容
# 键: (text_hash, voice)，值: 缓存的音频文件路径
_tts_cache: Dict[Tuple[str, str], str] = {}


def _get_cache_key(text: str, voice: str) -> Tuple[str, str]:
    """生成缓存键
    
    Args:
        text: 文本内容
        voice: 音色
        
    Returns:
        缓存键 (text_hash, voice)
    """
    # 使用 hashlib 生成文本的哈希值，避免长文本作为键
    text_hash = hashlib.md5(text.encode("utf-8")).hexdigest()
    return (text_hash, voice)


def _clear_cache():
    """清空缓存"""
    _tts_cache.clear()


def _print_progress_bar(
    current: int,
    total: int,
    prefix: str = "进度",
    suffix: str = "",
    decimals: int = 1,
    length: int = 50,
    fill: str = "█",
    print_end: str = "\r",
):
    """打印进度条
    
    Args:
        current: 当前进度
        total: 总进度
        prefix: 前缀文本
        suffix: 后缀文本
        decimals: 百分比小数位数
        length: 进度条长度
        fill: 填充字符
        print_end: 结束字符，默认为 \r 用于同一行更新
    """
    percent = ("{0:." + str(decimals) + "f}").format(100 * (current / float(total)))
    filled_length = int(length * current // total)
    bar = fill * filled_length + "-" * (length - filled_length)

    # 构建进度条字符串
    progress_str = f"\r{prefix} |{bar}| {percent}% {suffix}"

    # 输出到 stdout
    sys.stdout.write(progress_str)
    sys.stdout.flush()

    # 如果完成了，添加换行
    if current == total:
        sys.stdout.write("\n")
        sys.stdout.flush()


def subtitle_to_speech(
    srt_path: str,
    output_dir: str,
    voice: str = "冰糖",
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    progress_callback: Optional[Callable[[int, str], None]] = None,
    show_progress_bar: bool = True,
    use_cache: bool = True,
    cache_dir: Optional[str] = None,
) -> Tuple[bool, List[str]]:
    """字幕转语音

    解析 SRT 字幕文件，为每一句字幕生成对应的语音文件。

    Args:
        srt_path: SRT 字幕文件路径
        output_dir: 输出目录，语音文件将保存到这里
        voice: 音色选择 (冰糖, 茉莉, 苏打,白桦)
        api_key: Mimo API 密钥，如果为 None 则使用默认值
        base_url: Mimo API 基础地址，如果为 None 则使用默认值
        progress_callback: 进度回调函数，接收 (progress_percent, message)
        show_progress_bar: 是否显示进度条（默认为 True）
        use_cache: 是否使用缓存机制（默认为 True）
        cache_dir: 缓存目录，如果为 None 则使用输出目录下的 .cache 文件夹

    Returns:
        (success, audio_file_list)
        - success: 是否成功
        - audio_file_list: 生成的音频文件路径列表，按字幕顺序排列

    Raises:
        FileNotFoundError: 字幕文件不存在
        ValueError: 参数无效
    """
    # 统计信息
    cache_hits = 0
    api_calls = 0

    # 默认回调（不做任何事）
    def _default_callback(progress: int, message: str):
        pass

    if progress_callback is None:
        progress_callback = _default_callback

    # 检查文件是否存在
    srt_file = Path(srt_path)
    if not srt_file.exists():
        raise FileNotFoundError(f"字幕文件不存在: {srt_path}")

    # 创建输出目录
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    # 设置缓存目录
    if cache_dir is None:
        cache_path = output_path / ".cache"
    else:
        cache_path = Path(cache_dir)
    cache_path.mkdir(parents=True, exist_ok=True)

    progress_callback(5, "解析字幕文件")
    if show_progress_bar:
        _print_progress_bar(0, 100, prefix="初始化", suffix="解析字幕文件")

    try:
        # 解析字幕文件
        asr_data = ASRData.from_subtitle_file(srt_path)
        if not asr_data.segments:
            logger.warning("字幕文件为空")
            progress_callback(100, "完成（无字幕内容）")
            if show_progress_bar:
                _print_progress_bar(100, 100, prefix="完成", suffix="无字幕内容")
            return True, []

        logger.info(f"解析到 {len(asr_data.segments)} 条字幕")
        progress_callback(10, f"解析到 {len(asr_data.segments)} 条字幕")

        # 构建 TTS 配置
        tts_config = TTSConfig(
            model="mimo-v2.5-tts",
            api_key=api_key or "sk-c8bdv5j8pf31ocwxfa9phuakoq4yxq8ckgpvo8uohye1qnvq",
            base_url=base_url or "https://api.xiaomimimo.com/v1",
            voice=voice,
            response_format="wav",
        )

        # 创建 TTS 实例
        tts = MimoTTS(tts_config)

        # 构建 TTS 数据
        tts_segments = []
        for idx, seg in enumerate(asr_data.segments):
            # 使用 translated_text（如果存在），否则使用 text
            text = seg.translated_text or seg.text
            if text and text.strip():
                tts_segments.append(
                    TTSDataSeg(
                        text=text,
                        start_time=seg.start_time,
                        end_time=seg.end_time,
                        voice=voice,
                    )
                )

        if not tts_segments:
            logger.warning("没有有效的字幕文本")
            progress_callback(100, "完成（无有效字幕）")
            if show_progress_bar:
                _print_progress_bar(100, 100, prefix="完成", suffix="无有效字幕")
            return True, []

        tts_data = TTSData(segments=tts_segments)

        # 自定义进度回调
        audio_files = []
        total = len(tts_data.segments)

        # 合成语音（继承 BaseTTS 的批量合成功能）
        # 但我们需要自定义文件名格式，所以手动处理
        for idx, seg in enumerate(tts_data.segments):
            try:
                # 计算进度（基础进度 10%，合成占 85%，完成占 5%）
                base_progress = 10
                synthesis_progress = int((idx / total) * 85)
                current_progress = base_progress + synthesis_progress

                # 更新进度回调
                status_msg = f"正在合成: {idx + 1}/{total}"
                progress_callback(current_progress, status_msg)

                # 更新进度条
                if show_progress_bar:
                    _print_progress_bar(
                        idx + 1,
                        total,
                        prefix=f"合成中 ({idx + 1}/{total})",
                        suffix=f"缓存命中: {cache_hits}, API调用: {api_calls}",
                    )

                # 生成音频文件路径，使用 audio_序号.mp3 格式
                # 注意：Mimo 输出 wav，但我们可以转换为 mp3
                wav_path = output_path / f"audio_{idx + 1}.wav"
                mp3_path = output_path / f"audio_{idx + 1}.mp3"

                # 检查缓存
                text = seg.text.strip()
                cache_key = _get_cache_key(text, voice)
                cached_audio_found = False

                if use_cache:
                    # 首先检查内存缓存
                    if cache_key in _tts_cache:
                        cached_audio_path = _tts_cache[cache_key]
                        if Path(cached_audio_path).exists():
                            # 从缓存复制
                            logger.debug(f"使用内存缓存: {text[:30]}...")
                            cached_audio = AudioSegment.from_mp3(cached_audio_path)
                            cached_audio.export(str(mp3_path), format="mp3")
                            seg.audio_path = str(mp3_path)
                            audio_files.append(str(mp3_path))
                            cache_hits += 1
                            cached_audio_found = True

                    # 检查文件缓存
                    if not cached_audio_found:
                        cache_file = cache_path / f"{cache_key[0]}_{voice}.mp3"
                        if cache_file.exists():
                            logger.debug(f"使用文件缓存: {text[:30]}...")
                            cached_audio = AudioSegment.from_mp3(str(cache_file))
                            cached_audio.export(str(mp3_path), format="mp3")
                            seg.audio_path = str(mp3_path)
                            audio_files.append(str(mp3_path))
                            # 更新内存缓存
                            _tts_cache[cache_key] = str(mp3_path)
                            cache_hits += 1
                            cached_audio_found = True

                # 如果没有缓存，调用 API 合成
                if not cached_audio_found:
                    logger.debug(f"调用 API 合成: {text[:30]}...")
                    # 合成语音
                    tts._synthesize(seg, str(wav_path))

                    # 转换为 mp3
                    audio = AudioSegment.from_wav(str(wav_path))
                    audio.export(str(mp3_path), format="mp3")

                    # 删除临时 wav 文件
                    wav_path.unlink(missing_ok=True)

                    # 更新 segment 的 audio_path
                    seg.audio_path = str(mp3_path)
                    audio_files.append(str(mp3_path))

                    # 保存到缓存
                    if use_cache:
                        cache_file = cache_path / f"{cache_key[0]}_{voice}.mp3"
                        audio.export(str(cache_file), format="mp3")
                        _tts_cache[cache_key] = str(mp3_path)

                    api_calls += 1

                logger.debug(f"合成成功: {mp3_path}")

            except Exception as e:
                logger.error(f"合成失败 [{idx + 1}/{total}]: {str(e)}")
                raise

        # 完成后的进度更新
        progress_callback(95, "正在完成")
        if show_progress_bar:
            _print_progress_bar(
                total,
                total,
                prefix="完成",
                suffix=f"缓存命中: {cache_hits}, API调用: {api_calls}",
            )

        logger.info(f"成功生成 {len(audio_files)} 个音频文件")
        logger.info(f"缓存命中: {cache_hits}, API调用: {api_calls}")
        progress_callback(100, f"完成 (缓存: {cache_hits}, API: {api_calls})")

        return True, audio_files

    except Exception as e:
        logger.error(f"字幕转语音失败: {str(e)}")
        progress_callback(100, f"失败: {str(e)}")
        if show_progress_bar:
            _print_progress_bar(0, 100, prefix="失败", suffix=str(e))
        return False, []


def merge_audio_by_subtitle(
    audio_dir: str,
    srt_path: str,
    output_file: Optional[str] = None,
) -> Tuple[bool, str]:
    """根据字幕时间轴合并音频（解决语音重叠问题）

    读取 SRT 字幕文件和对应的音频文件，自动检测并修复时间重叠问题，确保语音片段无缝衔接。

    Args:
        audio_dir: 音频文件目录，包含 audio_1.mp3, audio_2.mp3 等文件
        srt_path: SRT 字幕文件路径
        output_file: 输出文件路径，默认保存为 audio_dir/merged_audio.mp3

    Returns:
        (success, output_path)
        - success: 是否成功
        - output_path: 合并后的音频文件路径

    Raises:
        FileNotFoundError: 字幕文件或音频文件不存在
    """
    # 检查字幕文件
    srt_file = Path(srt_path)
    if not srt_file.exists():
        raise FileNotFoundError(f"字幕文件不存在: {srt_path}")

    # 检查音频目录
    audio_path = Path(audio_dir)
    if not audio_path.exists():
        raise FileNotFoundError(f"音频目录不存在: {audio_dir}")

    # 确定输出文件
    if output_file is None:
        output_file = audio_path / "merged_audio.mp3"
    else:
        output_file = Path(output_file)
        output_file.parent.mkdir(parents=True, exist_ok=True)

    logger.info(f"开始合并音频，输出: {output_file}")

    try:
        # 解析字幕
        asr_data = ASRData.from_subtitle_file(srt_path)
        if not asr_data.segments:
            raise ValueError("字幕文件为空")

        logger.info(f"解析到 {len(asr_data.segments)} 条字幕")

        # 第一步：分析所有音频片段的实际时长
        audio_info = []  # 存储 (audio_segment, original_start_time, original_end_time, audio_duration)
        for idx, seg in enumerate(asr_data.segments):
            audio_file = audio_path / f"audio_{idx + 1}.mp3"

            if not audio_file.exists():
                logger.warning(f"音频文件不存在，跳过: {audio_file}")
                audio_info.append(None)
                continue

            try:
                # 加载音频
                audio = AudioSegment.from_mp3(str(audio_file))
                audio_duration_ms = len(audio)
                audio_info.append((audio, seg.start_time, seg.end_time, audio_duration_ms))
                logger.debug(f"音频 {idx + 1}: 原始时长 {seg.end_time - seg.start_time}ms, 实际音频 {audio_duration_ms}ms")
            except Exception as e:
                logger.error(f"加载音频失败 {audio_file}: {str(e)}")
                audio_info.append(None)

        # 第二步：计算调整后的时间轴，解决重叠问题
        adjusted_timings = []
        last_end_time = 0  # 上一个音频的结束时间
        overlap_fixed = 0  # 修复的重叠数量

        for idx, info in enumerate(audio_info):
            if info is None:
                adjusted_timings.append(None)
                continue

            audio, original_start, original_end, audio_duration = info

            # 根据原始字幕的开始时间和上一个音频的结束时间，确定新的开始时间
            # 原则：确保不与上一个音频重叠，同时尽量保持原始时间轴
            new_start_time = max(original_start, last_end_time)

            # 计算新的结束时间
            new_end_time = new_start_time + audio_duration

            # 检查是否与下一个字幕重叠（如果有下一个）
            if idx + 1 < len(audio_info) and audio_info[idx + 1] is not None:
                _, next_original_start, _, _ = audio_info[idx + 1]
                if new_end_time > next_original_start:
                    # 与下一个字幕的原始开始时间重叠，我们需要截断当前音频
                    # 但至少保留一个最小长度（比如100ms）
                    min_duration = 100
                    max_allowed_duration = next_original_start - new_start_time
                    if max_allowed_duration > min_duration:
                        audio = audio[:max_allowed_duration]
                        new_end_time = new_start_time + max_allowed_duration
                        logger.debug(f"音频 {idx + 1}: 为避免与下一个重叠，截断到 {max_allowed_duration}ms")
                    overlap_fixed += 1

            # 检查是否与上一个音频有重叠
            if new_start_time > original_start:
                overlap_fixed += 1
                logger.debug(f"音频 {idx + 1}: 检测到重叠，调整开始时间从 {original_start}ms 到 {new_start_time}ms")

            adjusted_timings.append((audio, new_start_time, new_end_time))
            last_end_time = new_end_time

        logger.info(f"时间轴调整完成，共修复 {overlap_fixed} 处重叠")

        # 第三步：创建合并后的音频
        # 计算最终需要的总时长
        total_duration_ms = last_end_time
        if total_duration_ms == 0:
            # 如果没有有效音频，使用字幕的原始总时长
            total_duration_ms = asr_data.segments[-1].end_time

        logger.info(f"音频总时长: {total_duration_ms / 1000:.2f} 秒")

        # 创建静音的基础音频
        merged_audio = AudioSegment.silent(duration=total_duration_ms)

        # 第四步：将调整后的音频片段叠加到基础音频上
        for idx, timing in enumerate(adjusted_timings):
            if timing is None:
                continue

            audio, start_time_ms, end_time_ms = timing

            # 将音频叠加到正确位置
            merged_audio = merged_audio.overlay(audio, position=start_time_ms)
            logger.debug(f"已添加音频 {idx + 1}: 位置 {start_time_ms}ms - {end_time_ms}ms")

        # 导出合并后的音频
        logger.info("正在导出合并后的音频...")
        merged_audio.export(str(output_file), format="mp3")

        # 验证结果
        output_duration_ms = len(merged_audio)
        logger.info(f"合并成功，音频时长: {output_duration_ms / 1000:.2f} 秒")

        return True, str(output_file)

    except Exception as e:
        logger.error(f"音频合并失败: {str(e)}")
        return False, ""


def get_subtitle_audio_mapping(
    audio_dir: str,
    srt_path: str,
) -> List[Tuple[int, Path, float, float]]:
    """获取字幕与音频文件的映射关系

    Args:
        audio_dir: 音频文件目录
        srt_path: SRT 字幕文件路径

    Returns:
        映射列表: [(subtitle_index, audio_file_path, start_time_sec, end_time_sec)]
    """
    result = []

    try:
        asr_data = ASRData.from_subtitle_file(srt_path)
        audio_path = Path(audio_dir)

        for idx, seg in enumerate(asr_data.segments):
            audio_file = audio_path / f"audio_{idx + 1}.mp3"
            if audio_file.exists():
                result.append((
                    idx + 1,
                    audio_file,
                    seg.start_time / 1000.0,
                    seg.end_time / 1000.0,
                ))

    except Exception as e:
        logger.error(f"获取映射失败: {str(e)}")

    return result
