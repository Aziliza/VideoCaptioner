# -*- coding: utf-8 -*-

import os
import sys
from pathlib import Path
from typing import Optional, List

from PyQt5.QtCore import Qt, pyqtSignal, QThread
from PyQt5.QtGui import QDropEvent
from PyQt5.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QSizePolicy,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
    QSplitter,
)
from qfluentwidgets import (
    Action,
    BodyLabel,
    CardWidget,
    CommandBar,
    FluentIcon as FIF,
    InfoBar,
    InfoBarPosition,
    LineEdit,
    PrimaryPushButton,
    ProgressBar,
    PushButton,
    SegmentedWidget,
    TitleLabel,
    ToolTipFilter,
    ToolTipPosition,
    DoubleSpinBox,
    SwitchButton,
    ComboBox,
    RoundMenu,
)

from videocaptioner.core.constant import (
    INFOBAR_DURATION_ERROR,
    INFOBAR_DURATION_SUCCESS,
    INFOBAR_DURATION_WARNING,
)
from videocaptioner.core.entities import SupportedSubtitleFormats, SupportedVideoFormats
from videocaptioner.core.utils.platform_utils import open_folder
from videocaptioner.core.utils.tts_utils import (
    merge_audio_by_subtitle,
    subtitle_to_speech,
)
from videocaptioner.core.utils.video_utils import replace_audio_track


class TTSSynthesisThread(QThread):
    """文本转语音合成线程"""

    finished = pyqtSignal(list, str)
    progress = pyqtSignal(int, str)
    error = pyqtSignal(str)

    def __init__(self, srt_path, output_dir, voice="冰糖", show_progress=True, use_cache=True):
        super().__init__()
        self.srt_path = srt_path
        self.output_dir = output_dir
        self.voice = voice
        self.show_progress = show_progress
        self.use_cache = use_cache

    def run(self):
        try:
            success, audio_files = subtitle_to_speech(
                self.srt_path,
                self.output_dir,
                self.voice,
                show_progress_bar=self.show_progress,
                use_cache=self.use_cache,
            )
            if success:
                self.finished.emit(audio_files, self.output_dir)
            else:
                self.error.emit("Text to speech failed")
        except Exception as e:
            self.error.emit(str(e))


class AudioMergeThread(QThread):
    """音频合并线程"""

    finished = pyqtSignal(str)
    progress = pyqtSignal(int, str)
    error = pyqtSignal(str)

    def __init__(self, audio_dir, srt_path, output_file=None):
        super().__init__()
        self.audio_dir = audio_dir
        self.srt_path = srt_path
        self.output_file = output_file

    def run(self):
        try:
            success, merged_path = merge_audio_by_subtitle(
                self.audio_dir,
                self.srt_path,
                self.output_file,
            )
            if success:
                self.finished.emit(merged_path)
            else:
                self.error.emit("Audio merge failed")
        except Exception as e:
            self.error.emit(str(e))


class AudioReplaceThread(QThread):
    """音轨替换线程"""

    finished = pyqtSignal(str)
    progress = pyqtSignal(int, str)
    error = pyqtSignal(str)

    def __init__(self, video_path, audio_path, output_path=None):
        super().__init__()
        self.video_path = video_path
        self.audio_path = audio_path
        self.output_path = output_path

    def run(self):
        try:
            success, output_path = replace_audio_track(
                self.video_path,
                self.audio_path,
                self.output_path,
            )
            if success:
                self.finished.emit(output_path)
            else:
                self.error.emit("Audio replace failed")
        except Exception as e:
            self.error.emit(str(e))


class TTSInterface(QWidget):
    """字幕配音与音轨处理界面 - 整合版本，作为主页的子界面"""

    finished = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("TTSInterface")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setAcceptDrops(True)
        self.audio_files = []
        self.audio_dir = None
        self.setup_ui()
        self.setup_style()
        self.setup_signals()
        self.installEventFilter(ToolTipFilter(self, 100, ToolTipPosition.BOTTOM))

    def setup_ui(self):
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setSpacing(20)
        self.main_layout.setContentsMargins(30, 10, 30, 30)

        # 分段控件
        self.pivot = SegmentedWidget(self)
        self.pivot.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)

        # 堆叠控件
        self.stacked_widget = QStackedWidget(self)

        # 添加子界面
        self.text_to_speech_widget = self.create_text_to_speech_widget()
        self.audio_merge_widget = self.create_audio_merge_widget()
        self.audio_replace_widget = self.create_audio_replace_widget()

        self.addSubInterface(
            self.text_to_speech_widget,
            "TextToSpeechWidget",
            self.tr("文本转语音"),
        )
        self.addSubInterface(
            self.audio_merge_widget,
            "AudioMergeWidget",
            self.tr("音频合并"),
        )
        self.addSubInterface(
            self.audio_replace_widget,
            "AudioReplaceWidget",
            self.tr("音轨替换"),
        )

        self.main_layout.addWidget(self.pivot)
        self.main_layout.addWidget(self.stacked_widget)
        self.stacked_widget.setCurrentWidget(self.text_to_speech_widget)
        self.pivot.setCurrentItem("TextToSpeechWidget")

        # 底部进度条和状态
        self.bottom_layout = QHBoxLayout()
        self.progress_bar = ProgressBar(self)
        self.status_label = BodyLabel(self.tr("就绪"), self)
        self.status_label.setMinimumWidth(150)
        self.status_label.setAlignment(Qt.AlignCenter)
        self.bottom_layout.addWidget(self.progress_bar, 1)
        self.bottom_layout.addWidget(self.status_label)
        self.main_layout.addLayout(self.bottom_layout)

    def create_text_to_speech_widget(self) -> QWidget:
        """创建文本转语音界面"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)

        # 创建分割器
        splitter = QSplitter(Qt.Horizontal, widget)

        # 左侧配置卡片
        config_card = CardWidget(widget)
        config_layout = QVBoxLayout(config_card)
        config_layout.setContentsMargins(20, 20, 20, 20)
        config_layout.setSpacing(20)

        # 字幕文件选择
        self.tts_subtitle_layout = QHBoxLayout()
        self.tts_subtitle_label = BodyLabel(self.tr("字幕文件"), widget)
        self.tts_subtitle_input = LineEdit(widget)
        self.tts_subtitle_input.setPlaceholderText(self.tr("选择或拖拽字幕文件"))
        self.tts_subtitle_input.setAcceptDrops(True)
        self.tts_subtitle_button = PushButton(self.tr("浏览"))
        self.tts_subtitle_layout.addWidget(self.tts_subtitle_label)
        self.tts_subtitle_layout.addWidget(self.tts_subtitle_input)
        self.tts_subtitle_layout.addWidget(self.tts_subtitle_button)
        config_layout.addLayout(self.tts_subtitle_layout)

        # 输出目录选择
        self.tts_output_layout = QHBoxLayout()
        self.tts_output_label = BodyLabel(self.tr("输出目录"), widget)
        self.tts_output_input = LineEdit(widget)
        self.tts_output_input.setPlaceholderText(self.tr("选择输出目录"))
        self.tts_output_button = PushButton(self.tr("浏览"))
        self.tts_output_layout.addWidget(self.tts_output_label)
        self.tts_output_layout.addWidget(self.tts_output_input)
        self.tts_output_layout.addWidget(self.tts_output_button)
        config_layout.addLayout(self.tts_output_layout)

        # 语音设置
        self.tts_voice_layout = QHBoxLayout()
        self.tts_voice_label = BodyLabel(self.tr("语音类型"), widget)
        self.tts_voice_combo = ComboBox(widget)
        self.tts_voice_combo.addItems(["冰糖", "茉莉", "苏打", "白桦"])
        self.tts_voice_combo.setCurrentText("冰糖")
        self.tts_voice_layout.addWidget(self.tts_voice_label)
        self.tts_voice_layout.addWidget(self.tts_voice_combo)
        config_layout.addLayout(self.tts_voice_layout)

        # 缓存设置
        self.tts_cache_layout = QHBoxLayout()
        self.tts_cache_label = BodyLabel(self.tr("启用缓存"), widget)
        self.tts_cache_switch = SwitchButton(widget)
        self.tts_cache_switch.setChecked(True)
        self.tts_cache_layout.addWidget(self.tts_cache_label)
        self.tts_cache_layout.addWidget(self.tts_cache_switch)
        config_layout.addLayout(self.tts_cache_layout)

        config_layout.addStretch()

        # 开始合成按钮
        self.tts_synthesize_button = PrimaryPushButton(
            self.tr("开始合成"), widget, icon=FIF.PLAY
        )
        self.tts_synthesize_button.setFixedHeight(40)
        config_layout.addWidget(self.tts_synthesize_button)

        splitter.addWidget(config_card)

        # 右侧预览区域
        preview_card = CardWidget(widget)
        preview_layout = QVBoxLayout(preview_card)
        preview_layout.setContentsMargins(20, 20, 20, 20)

        self.tts_preview_title = TitleLabel(self.tr("字幕预览"), widget)
        preview_layout.addWidget(self.tts_preview_title)

        self.tts_text_preview = QTextEdit(widget)
        self.tts_text_preview.setReadOnly(True)
        self.tts_text_preview.setPlaceholderText(self.tr("字幕内容预览..."))
        preview_layout.addWidget(self.tts_text_preview)

        splitter.addWidget(preview_card)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)

        layout.addWidget(splitter)
        return widget

    def create_audio_merge_widget(self) -> QWidget:
        """创建音频合并界面"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)

        # 顶部命令栏
        self.merge_command_bar = CommandBar(widget)
        self.setup_merge_command_bar()
        layout.addWidget(self.merge_command_bar)

        # 创建分割器
        splitter = QSplitter(Qt.Horizontal, widget)

        # 左侧配置卡片
        config_card = CardWidget(widget)
        config_layout = QVBoxLayout(config_card)
        config_layout.setContentsMargins(20, 20, 20, 20)
        config_layout.setSpacing(20)

        # 字幕文件选择
        self.merge_subtitle_layout = QHBoxLayout()
        self.merge_subtitle_label = BodyLabel(self.tr("字幕文件"), widget)
        self.merge_subtitle_input = LineEdit(widget)
        self.merge_subtitle_input.setPlaceholderText(self.tr("选择字幕文件"))
        self.merge_subtitle_button = PushButton(self.tr("浏览"))
        self.merge_subtitle_layout.addWidget(self.merge_subtitle_label)
        self.merge_subtitle_layout.addWidget(self.merge_subtitle_input)
        self.merge_subtitle_layout.addWidget(self.merge_subtitle_button)
        config_layout.addLayout(self.merge_subtitle_layout)

        # 音频目录选择
        self.merge_audio_dir_layout = QHBoxLayout()
        self.merge_audio_dir_label = BodyLabel(self.tr("音频目录"), widget)
        self.merge_audio_dir_input = LineEdit(widget)
        self.merge_audio_dir_input.setPlaceholderText(self.tr("选择音频目录"))
        self.merge_audio_dir_button = PushButton(self.tr("浏览"))
        self.merge_audio_dir_layout.addWidget(self.merge_audio_dir_label)
        self.merge_audio_dir_layout.addWidget(self.merge_audio_dir_input)
        self.merge_audio_dir_layout.addWidget(self.merge_audio_dir_button)
        config_layout.addLayout(self.merge_audio_dir_layout)

        # 输出文件
        self.merge_output_layout = QHBoxLayout()
        self.merge_output_label = BodyLabel(self.tr("输出文件"), widget)
        self.merge_output_input = LineEdit(widget)
        self.merge_output_input.setPlaceholderText(self.tr("默认自动生成"))
        self.merge_output_button = PushButton(self.tr("浏览"))
        self.merge_output_layout.addWidget(self.merge_output_label)
        self.merge_output_layout.addWidget(self.merge_output_input)
        self.merge_output_layout.addWidget(self.merge_output_button)
        config_layout.addLayout(self.merge_output_layout)

        config_layout.addStretch()

        # 开始合并按钮
        self.merge_button = PrimaryPushButton(
            self.tr("开始合并"), widget, icon=FIF.PLAY
        )
        self.merge_button.setFixedHeight(40)
        config_layout.addWidget(self.merge_button)

        splitter.addWidget(config_card)

        # 右侧音频列表
        audio_list_card = CardWidget(widget)
        audio_list_layout = QVBoxLayout(audio_list_card)
        audio_list_layout.setContentsMargins(20, 20, 20, 20)

        self.merge_list_title = TitleLabel(self.tr("音频文件列表"), widget)
        audio_list_layout.addWidget(self.merge_list_title)

        self.merge_audio_list_widget = QListWidget(widget)
        audio_list_layout.addWidget(self.merge_audio_list_widget)

        splitter.addWidget(audio_list_card)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)

        layout.addWidget(splitter)
        return widget

    def setup_merge_command_bar(self):
        """设置音频合并的命令栏"""
        # 添加上移按钮
        move_up_action = Action(FIF.UP, self.tr("上移"))
        move_up_action.triggered.connect(self.move_selected_audio_up)
        self.merge_command_bar.addAction(move_up_action)

        # 添加下移按钮
        move_down_action = Action(FIF.DOWN, self.tr("下移"))
        move_down_action.triggered.connect(self.move_selected_audio_down)
        self.merge_command_bar.addAction(move_down_action)

        self.merge_command_bar.addSeparator()

        # 添加删除按钮
        delete_action = Action(FIF.DELETE, self.tr("删除"))
        delete_action.triggered.connect(self.remove_selected_audio)
        self.merge_command_bar.addAction(delete_action)

        self.merge_command_bar.addSeparator()

        # 添加清空按钮
        clear_action = Action(FIF.CANCEL, self.tr("清空"))
        clear_action.triggered.connect(self.clear_audio_list)
        self.merge_command_bar.addAction(clear_action)

    def create_audio_replace_widget(self) -> QWidget:
        """创建音轨替换界面"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)

        # 配置卡片
        config_card = CardWidget(widget)
        config_layout = QVBoxLayout(config_card)
        config_layout.setContentsMargins(20, 20, 20, 20)
        config_layout.setSpacing(20)

        # 视频文件选择
        self.replace_video_layout = QHBoxLayout()
        self.replace_video_label = BodyLabel(self.tr("视频文件"), widget)
        self.replace_video_input = LineEdit(widget)
        self.replace_video_input.setPlaceholderText(self.tr("选择或拖拽视频文件"))
        self.replace_video_input.setAcceptDrops(True)
        self.replace_video_button = PushButton(self.tr("浏览"))
        self.replace_video_layout.addWidget(self.replace_video_label)
        self.replace_video_layout.addWidget(self.replace_video_input)
        self.replace_video_layout.addWidget(self.replace_video_button)
        config_layout.addLayout(self.replace_video_layout)

        # 音频文件选择
        self.replace_audio_layout = QHBoxLayout()
        self.replace_audio_label = BodyLabel(self.tr("音频文件"), widget)
        self.replace_audio_input = LineEdit(widget)
        self.replace_audio_input.setPlaceholderText(self.tr("选择或拖拽音频文件"))
        self.replace_audio_input.setAcceptDrops(True)
        self.replace_audio_button = PushButton(self.tr("浏览"))
        self.replace_audio_layout.addWidget(self.replace_audio_label)
        self.replace_audio_layout.addWidget(self.replace_audio_input)
        self.replace_audio_layout.addWidget(self.replace_audio_button)
        config_layout.addLayout(self.replace_audio_layout)

        # 输出文件
        self.replace_output_layout = QHBoxLayout()
        self.replace_output_label = BodyLabel(self.tr("输出文件"), widget)
        self.replace_output_input = LineEdit(widget)
        self.replace_output_input.setPlaceholderText(self.tr("默认自动命名"))
        self.replace_output_button = PushButton(self.tr("浏览"))
        self.replace_output_layout.addWidget(self.replace_output_label)
        self.replace_output_layout.addWidget(self.replace_output_input)
        self.replace_output_layout.addWidget(self.replace_output_button)
        config_layout.addLayout(self.replace_output_layout)

        config_layout.addStretch()

        # 开始替换按钮
        self.replace_button = PrimaryPushButton(
            self.tr("开始替换"), widget, icon=FIF.PLAY
        )
        self.replace_button.setFixedHeight(40)
        config_layout.addWidget(self.replace_button)

        layout.addWidget(config_card)

        # 说明信息
        info_card = CardWidget(widget)
        info_layout = QVBoxLayout(info_card)
        info_layout.setContentsMargins(20, 20, 20, 20)

        info_title = TitleLabel(self.tr("功能说明"), widget)
        info_layout.addWidget(info_title)

        info_text = BodyLabel(
            self.tr(
                "此功能使用 FFmpeg 流复制技术，不重新编码视频，直接替换视频中的音轨，保证处理效率和视频质量。\n\n"
                "输出文件会自动命名为原文件名加上 _tts_audio 后缀，避免覆盖原始文件。"
            ),
            widget,
        )
        info_text.setWordWrap(True)
        info_layout.addWidget(info_text)

        layout.addWidget(info_card)
        layout.addStretch()

        return widget

    def setup_style(self):
        # 去掉强制白色背景的样式，让 qfluentwidgets 自动处理主题
        self.setAttribute(Qt.WA_StyledBackground, True)
        # 设置 LineEdit 样式
        for line_edit in [
            self.tts_subtitle_input,
            self.tts_output_input,
            self.merge_subtitle_input,
            self.merge_audio_dir_input,
            self.merge_output_input,
            self.replace_video_input,
            self.replace_audio_input,
            self.replace_output_input,
        ]:
            line_edit.focusOutEvent = lambda e, le=line_edit: super(LineEdit, le).focusOutEvent(e)
            line_edit.paintEvent = lambda e, le=line_edit: super(LineEdit, le).paintEvent(e)
            line_edit.setStyleSheet(
                line_edit.styleSheet()
                + """
                QLineEdit {
                    border-radius: 15px;
                    padding: 0 20px;
                    background-color: transparent;
                    border: 1px solid rgba(255,255, 255, 0.08);
                }
                QLineEdit:focus[transparent=true] {
                    border: 1px solid rgba(47,141, 99, 0.48);
                }
            """
            )

    def setup_signals(self):
        self.stacked_widget.currentChanged.connect(self.onCurrentIndexChanged)

        # 文本转语音信号
        self.tts_subtitle_button.clicked.connect(self.choose_tts_subtitle_file)
        self.tts_output_button.clicked.connect(self.choose_tts_output_dir)
        self.tts_synthesize_button.clicked.connect(self.start_tts_synthesis)

        # 音频合并信号
        self.merge_subtitle_button.clicked.connect(self.choose_merge_subtitle_file)
        self.merge_audio_dir_button.clicked.connect(self.choose_merge_audio_dir)
        self.merge_output_button.clicked.connect(self.choose_merge_output_file)
        self.merge_button.clicked.connect(self.start_audio_merge)

        # 音轨替换信号
        self.replace_video_button.clicked.connect(self.choose_replace_video_file)
        self.replace_audio_button.clicked.connect(self.choose_replace_audio_file)
        self.replace_output_button.clicked.connect(self.choose_replace_output_file)
        self.replace_button.clicked.connect(self.start_audio_replace)

    def addSubInterface(self, widget, objectName, text):
        widget.setObjectName(objectName)
        self.stacked_widget.addWidget(widget)
        self.pivot.addItem(
            routeKey=objectName,
            text=text,
            onClick=lambda: self.stacked_widget.setCurrentWidget(widget),
        )

    def onCurrentIndexChanged(self, index):
        widget = self.stacked_widget.widget(index)
        if widget:
            self.pivot.setCurrentItem(widget.objectName())

    # ==================== 文本转语音功能 ====================
    def choose_tts_subtitle_file(self):
        subtitle_formats = " ".join([f".{fmt.value}" for fmt in SupportedSubtitleFormats])
        filter_str = f"{self.tr('字幕文件')} (*{subtitle_formats})"
        file_path, _ = QFileDialog.getOpenFileName(self, self.tr("选择字幕文件"), "", filter_str)
        if file_path:
            self.tts_subtitle_input.setText(file_path)
            self.preview_tts_subtitle(file_path)

    def preview_tts_subtitle(self, file_path):
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()
                self.tts_text_preview.setText(content)
        except Exception as e:
            InfoBar.warning(
                self.tr("预览失败"),
                str(e),
                duration=INFOBAR_DURATION_WARNING,
                parent=self,
            )

    def choose_tts_output_dir(self):
        dir_path = QFileDialog.getExistingDirectory(self, self.tr("选择输出目录"))
        if dir_path:
            self.tts_output_input.setText(dir_path)

    def start_tts_synthesis(self):
        subtitle_file = self.tts_subtitle_input.text()
        output_dir = self.tts_output_input.text()

        if not subtitle_file or not output_dir:
            InfoBar.error(
                self.tr("错误"),
                self.tr("请选择字幕文件和输出目录"),
                duration=INFOBAR_DURATION_ERROR,
                position=InfoBarPosition.TOP,
                parent=self,
            )
            return

        self.tts_synthesize_button.setEnabled(False)
        self.progress_bar.reset()
        self.progress_bar.resume()
        self.status_label.setText(self.tr("正在合成..."))

        self.tts_thread = TTSSynthesisThread(
            subtitle_file,
            output_dir,
            voice=self.tts_voice_combo.currentText(),
            show_progress=False,
            use_cache=self.tts_cache_switch.isChecked(),
        )
        self.tts_thread.finished.connect(self.on_tts_finished)
        self.tts_thread.error.connect(self.on_tts_error)
        self.tts_thread.start()

    def on_tts_finished(self, audio_files: List[str], output_dir: str):
        self.tts_synthesize_button.setEnabled(True)
        self.progress_bar.setValue(100)
        self.status_label.setText(self.tr("合成完成"))

        InfoBar.success(
            self.tr("成功"),
            self.tr(f"已生成 {len(audio_files)} 个音频文件"),
            duration=INFOBAR_DURATION_SUCCESS,
            position=InfoBarPosition.TOP,
            parent=self,
        )

        # 自动切换到音频合并界面
        self.set_audio_files_for_merge(audio_files, output_dir)
        self.stacked_widget.setCurrentWidget(self.audio_merge_widget)
        self.pivot.setCurrentItem("AudioMergeWidget")

        open_folder(output_dir)

    def on_tts_error(self, error: str):
        self.tts_synthesize_button.setEnabled(True)
        self.progress_bar.error()
        self.status_label.setText(self.tr("合成失败"))

        InfoBar.error(
            self.tr("错误"),
            str(error),
            duration=INFOBAR_DURATION_ERROR,
            position=InfoBarPosition.TOP,
            parent=self,
        )

    # ==================== 音频合并功能 ====================
    def set_audio_files_for_merge(self, audio_files: List[str], audio_dir: str):
        """设置音频文件到合并界面"""
        self.audio_files = audio_files
        self.audio_dir = audio_dir
        self.merge_audio_dir_input.setText(audio_dir)
        self.merge_audio_list_widget.clear()

        for file in audio_files:
            item = QListWidgetItem(Path(file).name)
            item.setData(Qt.UserRole, file)
            self.merge_audio_list_widget.addItem(item)

        # 尝试自动查找字幕文件
        if not self.merge_subtitle_input.text():
            srt_files = list(Path(audio_dir).parent.glob("*.srt"))
            if srt_files:
                self.merge_subtitle_input.setText(str(srt_files[0]))

    def move_selected_audio_up(self):
        current_row = self.merge_audio_list_widget.currentRow()
        if current_row > 0:
            item = self.merge_audio_list_widget.takeItem(current_row)
            self.merge_audio_list_widget.insertItem(current_row - 1, item)
            self.merge_audio_list_widget.setCurrentRow(current_row - 1)

            if current_row - 1 < len(self.audio_files):
                self.audio_files[current_row], self.audio_files[current_row - 1] = (
                    self.audio_files[current_row - 1],
                    self.audio_files[current_row],
                )

    def move_selected_audio_down(self):
        current_row = self.merge_audio_list_widget.currentRow()
        if current_row < self.merge_audio_list_widget.count() - 1:
            item = self.merge_audio_list_widget.takeItem(current_row)
            self.merge_audio_list_widget.insertItem(current_row + 1, item)
            self.merge_audio_list_widget.setCurrentRow(current_row + 1)

            if current_row + 1 < len(self.audio_files):
                self.audio_files[current_row], self.audio_files[current_row + 1] = (
                    self.audio_files[current_row + 1],
                    self.audio_files[current_row],
                )

    def remove_selected_audio(self):
        current_row = self.merge_audio_list_widget.currentRow()
        if current_row >= 0:
            self.merge_audio_list_widget.takeItem(current_row)
            if current_row < len(self.audio_files):
                self.audio_files.pop(current_row)

    def clear_audio_list(self):
        self.merge_audio_list_widget.clear()
        self.audio_files = []

    def choose_merge_subtitle_file(self):
        subtitle_formats = " ".join([f".{fmt.value}" for fmt in SupportedSubtitleFormats])
        filter_str = f"{self.tr('字幕文件')} (*{subtitle_formats})"
        file_path, _ = QFileDialog.getOpenFileName(self, self.tr("选择字幕文件"), "", filter_str)
        if file_path:
            self.merge_subtitle_input.setText(file_path)

    def choose_merge_audio_dir(self):
        dir_path = QFileDialog.getExistingDirectory(self, self.tr("选择音频目录"))
        if dir_path:
            self.merge_audio_dir_input.setText(dir_path)
            self.scan_audio_dir(dir_path)

    def scan_audio_dir(self, dir_path):
        audio_exts = [".mp3", ".wav", ".m4a", ".flac"]
        self.audio_files = []
        self.merge_audio_list_widget.clear()

        for file in os.listdir(dir_path):
            ext = Path(file).suffix.lower()
            if ext in audio_exts:
                file_path = str(Path(dir_path) / file)
                self.audio_files.append(file_path)
                item = QListWidgetItem(Path(file).name)
                item.setData(Qt.UserRole, file_path)
                self.merge_audio_list_widget.addItem(item)

        self.audio_dir = dir_path

    def choose_merge_output_file(self):
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            self.tr("保存合并后的音频"),
            "",
            "MP3 Audio (*.mp3);;WAV Audio (*.wav)",
        )
        if file_path:
            self.merge_output_input.setText(file_path)

    def start_audio_merge(self):
        subtitle_file = self.merge_subtitle_input.text()
        audio_dir = self.merge_audio_dir_input.text()
        output_file = self.merge_output_input.text() or None

        if not subtitle_file or not audio_dir:
            InfoBar.error(
                self.tr("错误"),
                self.tr("请选择字幕文件和音频目录"),
                duration=INFOBAR_DURATION_ERROR,
                position=InfoBarPosition.TOP,
                parent=self,
            )
            return

        if len(self.audio_files) == 0:
            InfoBar.warning(
                self.tr("警告"),
                self.tr("没有找到音频文件"),
                duration=INFOBAR_DURATION_WARNING,
                position=InfoBarPosition.TOP,
                parent=self,
            )
            return

        self.merge_button.setEnabled(False)
        self.progress_bar.reset()
        self.progress_bar.resume()
        self.status_label.setText(self.tr("正在合并..."))

        self.merge_thread = AudioMergeThread(
            audio_dir,
            subtitle_file,
            output_file,
        )
        self.merge_thread.finished.connect(self.on_merge_finished)
        self.merge_thread.error.connect(self.on_merge_error)
        self.merge_thread.start()

    def on_merge_finished(self, merged_path: str):
        self.merge_button.setEnabled(True)
        self.progress_bar.setValue(100)
        self.status_label.setText(self.tr("合并完成"))

        InfoBar.success(
            self.tr("成功"),
            self.tr("音频已合并到: ") + merged_path,
            duration=INFOBAR_DURATION_SUCCESS,
            position=InfoBarPosition.TOP,
            parent=self,
        )

        # 自动切换到音轨替换界面
        self.set_audio_file_for_replace(merged_path)
        self.stacked_widget.setCurrentWidget(self.audio_replace_widget)
        self.pivot.setCurrentItem("AudioReplaceWidget")

        open_folder(os.path.dirname(merged_path))

    def on_merge_error(self, error: str):
        self.merge_button.setEnabled(True)
        self.progress_bar.error()
        self.status_label.setText(self.tr("合并失败"))

        InfoBar.error(
            self.tr("错误"),
            str(error),
            duration=INFOBAR_DURATION_ERROR,
            position=InfoBarPosition.TOP,
            parent=self,
        )

    # ==================== 音轨替换功能 ====================
    def set_audio_file_for_replace(self, audio_path: str):
        """设置音频文件到替换界面"""
        self.replace_audio_input.setText(audio_path)

        # 尝试自动查找对应的视频文件
        audio_dir = Path(audio_path).parent
        video_exts = [f".{fmt.value}" for fmt in SupportedVideoFormats]
        for file in os.listdir(audio_dir):
            ext = Path(file).suffix.lower()
            if ext in video_exts and "_tts_audio" not in file:
                self.replace_video_input.setText(str(audio_dir / file))
                break

    def choose_replace_video_file(self):
        video_formats = " ".join([f".{fmt.value}" for fmt in SupportedVideoFormats])
        filter_str = f"{self.tr('视频文件')} (*{video_formats})"
        file_path, _ = QFileDialog.getOpenFileName(self, self.tr("选择视频文件"), "", filter_str)
        if file_path:
            self.replace_video_input.setText(file_path)

    def choose_replace_audio_file(self):
        audio_formats = "*.mp3 *.wav *.m4a *.flac *.aac"
        filter_str = f"{self.tr('音频文件')} ({audio_formats})"
        file_path, _ = QFileDialog.getOpenFileName(self, self.tr("选择音频文件"), "", filter_str)
        if file_path:
            self.replace_audio_input.setText(file_path)

    def choose_replace_output_file(self):
        video_formats = " ".join([f".{fmt.value}" for fmt in SupportedVideoFormats])
        filter_str = f"{self.tr('视频文件')} (*{video_formats})"
        file_path, _ = QFileDialog.getSaveFileName(self, self.tr("保存替换后的视频"), "", filter_str)
        if file_path:
            self.replace_output_input.setText(file_path)

    def start_audio_replace(self):
        video_file = self.replace_video_input.text()
        audio_file = self.replace_audio_input.text()
        output_file = self.replace_output_input.text() or None

        if not video_file or not audio_file:
            InfoBar.error(
                self.tr("错误"),
                self.tr("请选择视频文件和音频文件"),
                duration=INFOBAR_DURATION_ERROR,
                position=InfoBarPosition.TOP,
                parent=self,
            )
            return

        self.replace_button.setEnabled(False)
        self.progress_bar.reset()
        self.progress_bar.resume()
        self.status_label.setText(self.tr("正在替换..."))

        self.replace_thread = AudioReplaceThread(
            video_file,
            audio_file,
            output_file,
        )
        self.replace_thread.finished.connect(self.on_replace_finished)
        self.replace_thread.error.connect(self.on_replace_error)
        self.replace_thread.start()

    def on_replace_finished(self, output_path: str):
        self.replace_button.setEnabled(True)
        self.progress_bar.setValue(100)
        self.status_label.setText(self.tr("替换完成"))

        InfoBar.success(
            self.tr("成功"),
            self.tr("音轨已替换，输出文件: ") + output_path,
            duration=INFOBAR_DURATION_SUCCESS,
            position=InfoBarPosition.TOP,
            parent=self,
        )

        open_folder(os.path.dirname(output_path))
        self.finished.emit()

    def on_replace_error(self, error: str):
        self.replace_button.setEnabled(True)
        self.progress_bar.error()
        self.status_label.setText(self.tr("替换失败"))

        InfoBar.error(
            self.tr("错误"),
            str(error),
            duration=INFOBAR_DURATION_ERROR,
            position=InfoBarPosition.TOP,
            parent=self,
        )

    def dragEnterEvent(self, event: QDropEvent):
        event.accept() if event.mimeData().hasUrls() else event.ignore()

    def dropEvent(self, event: QDropEvent):
        files = [u.toLocalFile() for u in event.mimeData().urls()]
        for file_path in files:
            if os.path.isfile(file_path):
                file_ext = Path(file_path).suffix.lower()
                current_widget = self.stacked_widget.currentWidget()

                if current_widget == self.text_to_speech_widget:
                    if file_ext in [f".{fmt.value}" for fmt in SupportedSubtitleFormats]:
                        self.tts_subtitle_input.setText(file_path)
                        self.preview_tts_subtitle(file_path)
                        InfoBar.success(
                            self.tr("导入成功"),
                            self.tr("字幕文件已导入"),
                            duration=INFOBAR_DURATION_SUCCESS,
                            parent=self,
                        )
                        break
                elif current_widget == self.audio_merge_widget:
                    if os.path.isdir(file_path):
                        self.merge_audio_dir_input.setText(file_path)
                        self.scan_audio_dir(file_path)
                        InfoBar.success(
                            self.tr("导入成功"),
                            self.tr("已扫描音频目录"),
                            duration=INFOBAR_DURATION_SUCCESS,
                            parent=self,
                        )
                    elif file_ext in [f".{fmt.value}" for fmt in SupportedSubtitleFormats]:
                        self.merge_subtitle_input.setText(file_path)
                        InfoBar.success(
                            self.tr("导入成功"),
                            self.tr("字幕文件已导入"),
                            duration=INFOBAR_DURATION_SUCCESS,
                            parent=self,
                        )
                        break
                elif current_widget == self.audio_replace_widget:
                    if file_ext in [f".{fmt.value}" for fmt in SupportedVideoFormats]:
                        self.replace_video_input.setText(file_path)
                        InfoBar.success(
                            self.tr("导入成功"),
                            self.tr("视频文件已导入"),
                            duration=INFOBAR_DURATION_SUCCESS,
                            parent=self,
                        )
                        break
                    elif file_ext in [".mp3", ".wav", ".m4a", ".flac", ".aac"]:
                        self.replace_audio_input.setText(file_path)
                        InfoBar.success(
                            self.tr("导入成功"),
                            self.tr("音频文件已导入"),
                            duration=INFOBAR_DURATION_SUCCESS,
                            parent=self,
                        )
                        break

    def closeEvent(self, event):
        super().closeEvent(event)
