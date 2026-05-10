"""
字幕转语音功能使用示例

这个示例展示了如何使用我们新开发的功能：
1. subtitle_to_speech() - 将字幕文件转换为语音文件
2. merge_audio_by_subtitle() - 根据字幕时间轴合并语音文件
3. replace_audio_track() - 使用 FFmpeg 替换视频中的音轨

新增功能：
- 进度条显示 (show_progress_bar=True)
- 内容缓存机制 (use_cache=True)
- 自定义缓存目录 (cache_dir="...")
- 视频音轨替换功能
"""

from pathlib import Path

from videocaptioner.core.utils.tts_utils import (
    _clear_cache,
    get_subtitle_audio_mapping,
    merge_audio_by_subtitle,
    subtitle_to_speech,
)

from videocaptioner.core.utils.video_utils import replace_audio_track


def example_subtitle_to_speech_basic():
    """
    示例 1: 基础字幕转语音（使用进度条）
    """
    print("=== 示例 1: 基础字幕转语音（带进度条） ===\n")

    # 配置参数
    srt_path = "path/to/your/subtitle.srt"  # 替换为你的字幕文件路径
    output_dir = "path/to/output/audio"      # 替换为输出目录
    voice = "冰糖"                           # 可选：冰糖、茉莉、苏打、白桦

    # 检查示例文件是否存在（这里使用测试文件作为示例）
    test_srt = Path("tests/fixtures/subtitle/sample_en.srt")
    if test_srt.exists():
        srt_path = str(test_srt)
        output_dir = "example_output"

    print(f"字幕文件: {srt_path}")
    print(f"输出目录: {output_dir}")
    print(f"使用音色: {voice}")
    print("启用进度条: True")
    print("启用缓存: True\n")

    # 调用字幕转语音
    try:
        success, audio_files = subtitle_to_speech(
            srt_path=srt_path,
            output_dir=output_dir,
            voice=voice,
            show_progress_bar=True,  # 显示进度条
            use_cache=True,          # 启用缓存
        )

        if success:
            print(f"\n成功！生成了 {len(audio_files)} 个音频文件:")
            for i, audio_file in enumerate(audio_files, 1):
                print(f"  {i}. {audio_file}")
        else:
            print("\n处理失败！")

    except Exception as e:
        print(f"\n发生错误: {e}")


def example_subtitle_to_speech_with_cache():
    """
    示例 2: 带缓存的字幕转语音（展示缓存优势）
    """
    print("\n=== 示例 2: 带缓存的字幕转语音 ===\n")

    test_srt = Path("tests/fixtures/subtitle/sample_en.srt")
    if not test_srt.exists():
        print("示例文件不存在，跳过此示例\n")
        return

    srt_path = str(test_srt)
    output_dir_1 = "example_output_first"
    output_dir_2 = "example_output_second"
    voice = "冰糖"

    # 第一次调用（无缓存）
    print("第一次调用（无缓存）：")
    try:
        _clear_cache()  # 清空缓存确保第一次没有缓存
        success, audio_files = subtitle_to_speech(
            srt_path=srt_path,
            output_dir=output_dir_1,
            voice=voice,
            show_progress_bar=False,
            use_cache=True,
        )
        print(f"成功！生成 {len(audio_files)} 个文件\n")
    except Exception as e:
        print(f"错误: {e}\n")
        return

    # 第二次调用（有缓存）
    print("第二次调用（使用缓存）：")
    try:
        success, audio_files = subtitle_to_speech(
            srt_path=srt_path,
            output_dir=output_dir_2,
            voice=voice,
            show_progress_bar=True,
            use_cache=True,
        )
        print(f"成功！生成 {len(audio_files)} 个文件\n")
        print("注意观察进度条显示的缓存命中次数！")
    except Exception as e:
        print(f"错误: {e}\n")
        return


def example_merge_audio():
    """
    示例 3: 根据字幕时间轴合并音频
    """
    print("\n=== 示例 3: 合并音频 ===\n")

    # 配置参数
    audio_dir = "path/to/audio/files"  # 替换为音频文件目录
    srt_path = "path/to/subtitle.srt"  # 替换为字幕文件路径
    output_file = "path/to/merged.mp3"  # 可选，默认为 audio_dir/merged_audio.mp3

    print(f"音频目录: {audio_dir}")
    print(f"字幕文件: {srt_path}")

    # 调用音频合并
    try:
        success, merged_path = merge_audio_by_subtitle(
            audio_dir=audio_dir,
            srt_path=srt_path,
            output_file=output_file,
        )

        if success:
            print(f"\n成功！合并后的音频文件: {merged_path}")
        else:
            print("\n合并失败！")

    except Exception as e:
        print(f"\n发生错误: {e}")


def example_get_mapping():
    """
    示例 4: 获取字幕与音频的映射关系
    """
    print("\n=== 示例 4: 获取映射关系 ===\n")

    # 配置参数
    audio_dir = "path/to/audio/files"
    srt_path = "path/to/subtitle.srt"

    # 获取映射
    mapping = get_subtitle_audio_mapping(audio_dir, srt_path)

    print(f"找到 {len(mapping)} 个映射:")
    for idx, audio_path, start_sec, end_sec in mapping:
        print(
            f"  字幕 {idx}: {audio_path.name} "
            f"({start_sec:.2f}s - {end_sec:.2f}s)"
        )


def example_replace_audio_track():
    """
    示例 5: 替换视频音轨
    """
    print("\n=== 示例 5: 替换视频音轨 ===\n")

    # 配置参数
    video_path = "path/to/your/video.mp4"  # 替换为你的视频文件路径
    audio_path = "path/to/your/tts_audio.mp3"  # 替换为合并后的 TTS 音频文件
    output_path = None  # 可选，默认自动命名为 {video_name}_tts_audio.mp4

    print(f"输入视频: {video_path}")
    print(f"输入音频: {audio_path}")
    if output_path:
        print(f"输出文件: {output_path}")
    else:
        print("输出文件: 自动命名")
    print()

    # 调用音轨替换
    try:
        success, final_output = replace_audio_track(
            video_path=video_path,
            audio_path=audio_path,
            output_path=output_path,
        )

        if success:
            print(f"\n成功！音轨已替换，输出文件: {final_output}")
        else:
            print("\n替换失败！")

    except FileNotFoundError as e:
        print(f"\n文件未找到: {e}")
    except Exception as e:
        print(f"\n发生错误: {e}")


def example_replace_audio_with_progress():
    """
    示例 6: 带进度回调的音轨替换
    """
    print("\n=== 示例 6: 带进度回调的音轨替换 ===\n")

    # 配置参数
    video_path = "path/to/your/video.mp4"
    audio_path = "path/to/your/tts_audio.mp3"

    print(f"输入视频: {video_path}")
    print(f"输入音频: {audio_path}")
    print()

    # 定义进度回调函数
    def progress_callback(progress, message):
        print(f"[{progress}%] {message}")

    # 调用音轨替换
    try:
        success, final_output = replace_audio_track(
            video_path=video_path,
            audio_path=audio_path,
            progress_callback=progress_callback,
        )

        if success:
            print(f"\n成功！输出文件: {final_output}")
        else:
            print("\n替换失败！")

    except Exception as e:
        print(f"\n发生错误: {e}")


def print_feature_overview():
    """
    打印新增功能概览
    """
    print("\n=== 功能概览 ===\n")
    
    print("1. 字幕转语音进度条显示 (show_progress_bar=True):")
    print("   - 实时显示当前处理的字幕序号")
    print("   - 显示总进度百分比")
    print("   - 显示缓存命中次数和 API 调用次数\n")
    
    print("2. 字幕内容缓存机制 (use_cache=True):")
    print("   - 基于文本内容和音色组合的缓存")
    print("   - 使用 MD5 哈希作为缓存键，避免长文本占用")
    print("   - 双层缓存：内存缓存 + 文件缓存")
    print("   - 避免重复调用 API，节约成本\n")
    
    print("3. 自定义缓存目录 (cache_dir=\"...\"):")
    print("   - 可选参数，默认使用输出目录下的 .cache 文件夹")
    print("   - 可以指定全局缓存目录，在多个项目间共享缓存\n")
    
    print("4. 视频音轨替换功能 (replace_audio_track()):")
    print("   - 使用 FFmpeg 流复制，不重新编码视频")
    print("   - 自动命名输出文件，避免覆盖原文件")
    print("   - 支持进度回调，实时显示处理进度")
    print("   - 自动验证输出文件的音视频完整性\n")


if __name__ == "__main__":
    print("视频字幕配音功能示例\n")
    print("注意：此示例需要有效的 API key 才能运行\n")
    
    print_feature_overview()

    print("可用示例函数：")
    print("  - example_subtitle_to_speech_basic(): 基础字幕转语音（带进度条）")
    print("  - example_subtitle_to_speech_with_cache(): 带缓存的字幕转语音")
    print("  - example_merge_audio(): 合并音频")
    print("  - example_get_mapping(): 获取映射关系")
    print("  - example_replace_audio_track(): 替换视频音轨")
    print("  - example_replace_audio_with_progress(): 带进度回调的音轨替换")
    
    print("\n更多使用方法请参考代码注释和测试文件！")
