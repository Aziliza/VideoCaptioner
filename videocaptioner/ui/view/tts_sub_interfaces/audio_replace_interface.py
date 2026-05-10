# -*- coding: utf-8 -*-

import os
from pathlib import Path
from typing import Optional

from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtGui import QDropEvent
from PyQt5.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QVBoxLayout,
    QWidget,
)
from qfluentwidgets import (
    BodyLabel,
    CardWidget,
    InfoBar,
    InfoBarPosition,
    LineEdit,
    PrimaryPushButton,
    ProgressBar,
    PushButton,
    TitleLabel,
    ToolTipFilter,
    ToolTipPosition,
    DoubleSpinBox,
)
from qfluentwidgets import FluentIcon as FIF

from videocaptioner.core.constant import (
    INFOBAR_DURATION_ERROR,
    INFOBAR_DURATION_SUCCESS,
    INFOBAR_DURATION_WARNING,
)
from videocaptioner.core.entities import SupportedVideoFormats
from videocaptioner.core.utils.platform_utils import open_folder
from videocaptioner.core.utils.video_utils import replace_audio_track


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


class AudioReplaceInterface(QWidget):
    """音轨替换界面"""

    replace_finished = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("AudioReplaceInterface")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setAcceptDrops(True)
        self.setup_ui()
        self.setup_style()
        self.setup_signals()
        self.installEventFilter(ToolTipFilter(self, 100, ToolTipPosition.BOTTOM))

    def setup_ui(self):
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setSpacing(20)

        # 标题
        title_layout = QHBoxLayout()
        self.title_label = TitleLabel(self.tr("音轨替换"), self)
        title_layout.addWidget(self.title_label)
        title_layout.addStretch()
        self.main_layout.addLayout(title_layout)

        # 配置卡片
        self.config_card = CardWidget(self)
        self.config_layout = QVBoxLayout(self.config_card)
        self.config_layout.setContentsMargins(20, 20, 20, 20)
        self.config_layout.setSpacing(20)

        # 视频文件选择
        self.video_layout = QHBoxLayout()
        self.video_label = BodyLabel(self.tr("视频文件"), self)
        self.video_input = LineEdit(self)
        self.video_input.setPlaceholderText(self.tr("选择或拖拽视频文件"))
        self.video_input.setAcceptDrops(True)
        self.video_button = PushButton(self.tr("浏览"))
        self.video_layout.addWidget(self.video_label)
        self.video_layout.addWidget(self.video_input)
        self.video_layout.addWidget(self.video_button)
        self.config_layout.addLayout(self.video_layout)

        # 音频文件选择
        self.audio_layout = QHBoxLayout()
        self.audio_label = BodyLabel(self.tr("音频文件"), self)
        self.audio_input = LineEdit(self)
        self.audio_input.setPlaceholderText(self.tr("选择或拖拽音频文件"))
        self.audio_input.setAcceptDrops(True)
        self.audio_button = PushButton(self.tr("浏览"))
        self.audio_layout.addWidget(self.audio_label)
        self.audio_layout.addWidget(self.audio_input)
        self.audio_layout.addWidget(self.audio_button)
        self.config_layout.addLayout(self.audio_layout)

        # 输出文件
        self.output_layout = QHBoxLayout()
        self.output_label = BodyLabel(self.tr("输出文件"), self)
        self.output_input = LineEdit(self)
        self.output_input.setPlaceholderText(self.tr("自动生成或自定义输出路径"))
        self.output_button = PushButton(self.tr("浏览"))
        self.output_layout.addWidget(self.output_label)
        self.output_layout.addWidget(self.output_input)
        self.output_layout.addWidget(self.output_button)
        self.config_layout.addLayout(self.output_layout)

        self.config_layout.addStretch()

        # 开始替换按钮
        self.replace_button = PrimaryPushButton(
            self.tr("开始替换"), self, icon=FIF.PLAY
        )
        self.replace_button.setFixedHeight(40)
        self.config_layout.addWidget(self.replace_button)

        self.main_layout.addWidget(self.config_card)

        # 说明信息
        self.info_card = CardWidget(self)
        self.info_layout = QVBoxLayout(self.info_card)
        self.info_layout.setContentsMargins(20, 20, 20, 20)

        self.info_title = TitleLabel(self.tr("功能说明"), self)
        self.info_layout.addWidget(self.info_title)

        self.info_text = BodyLabel(
            self.tr(
                "此功能使用 FFmpeg 流复制技术，不重新编码视频，"
                "直接替换视频中的音轨，保证处理效率和视频质量。"
                "\n\n输出文件会自动命名为原文件名加上 _tts_audio 后缀，"
                "避免覆盖原始文件。"
            ),
            self,
        )
        self.info_text.setWordWrap(True)
        self.info_layout.addWidget(self.info_text)

        self.main_layout.addWidget(self.info_card)
        self.main_layout.addStretch()

        # 底部进度条和状态
        self.bottom_layout = QHBoxLayout()
        self.progress_bar = ProgressBar(self)
        self.status_label = BodyLabel(self.tr("就绪"), self)
        self.status_label.setMinimumWidth(150)
        self.status_label.setAlignment(Qt.AlignCenter)
        self.bottom_layout.addWidget(self.progress_bar, 1)
        self.bottom_layout.addWidget(self.status_label)
        self.main_layout.addLayout(self.bottom_layout)

    def setup_style(self):
        self.setStyleSheet(
            """
            AudioReplaceInterface{background: white}
        """
        )

    def setup_signals(self):
        self.video_button.clicked.connect(self.choose_video_file)
        self.audio_button.clicked.connect(self.choose_audio_file)
        self.output_button.clicked.connect(self.choose_output_file)
        self.replace_button.clicked.connect(self.start_replace)

    def set_audio_file(self, audio_path):
        """设置音频文件（从上一步过来时调用）"""
        self.audio_input.setText(audio_path)

        # 尝试自动查找对应的视频文件
        audio_dir = Path(audio_path).parent
        video_exts = [f".{fmt.value}" for fmt in SupportedVideoFormats]
        for file in os.listdir(audio_dir):
            ext = os.path.splitext(file)[1].lower()
            if ext in video_exts and "_tts_audio" not in file:
                video_path = str(audio_dir / file)
                self.video_input.setText(video_path)
                break

    def choose_video_file(self):
        video_formats = " ".join(f"*.{fmt.value}" for fmt in SupportedVideoFormats)
        filter_str = f"{self.tr('视频文件')} ({video_formats})"

        file_path, _ = QFileDialog.getOpenFileName(
            self, self.tr("选择视频文件"), "", filter_str
        )
        if file_path:
            self.video_input.setText(file_path)

    def choose_audio_file(self):
        audio_formats = "*.mp3 *.wav *.m4a *.flac *.aac"
        filter_str = f"{self.tr('音频文件')} ({audio_formats})"

        file_path, _ = QFileDialog.getOpenFileName(
            self, self.tr("选择音频文件"), "", filter_str
        )
        if file_path:
            self.audio_input.setText(file_path)

    def choose_output_file(self):
        video_formats = " ".join(f"*.{fmt.value}" for fmt in SupportedVideoFormats)
        filter_str = f"{self.tr('视频文件')} ({video_formats})"

        file_path, _ = QFileDialog.getSaveFileName(
            self, self.tr("保存替换后的视频"), "", filter_str
        )
        if file_path:
            self.output_input.setText(file_path)

    def start_replace(self):
        video_file = self.video_input.text()
        audio_file = self.audio_input.text()
        output_file = self.output_input.text() or None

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

    def on_replace_finished(self, output_path):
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

        # 发射信号
        self.replace_finished.emit(output_path)

        # 打开输出文件夹
        open_folder(os.path.dirname(output_path))

    def on_replace_error(self, error):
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

    def dragEnterEvent(self, event):
        event.accept() if event.mimeData().hasUrls() else event.ignore()

    def dropEvent(self, event: QDropEvent):
        files = [u.toLocalFile() for u in event.mimeData().urls()]
        for file_path in files:
            if os.path.isfile(file_path):
                file_ext = os.path.splitext(file_path)[1][1:].lower()
                if file_ext in {fmt.value for fmt in SupportedVideoFormats}:
                    self.video_input.setText(file_path)
                    InfoBar.success(
                        self.tr("导入成功"),
                        self.tr("视频文件已导入"),
                        duration=INFOBAR_DURATION_SUCCESS,
                        parent=self,
                    )
                    break
                elif file_ext in {"mp3", "wav", "m4a", "flac", "aac"}:
                    self.audio_input.setText(file_path)
                    InfoBar.success(
                        self.tr("导入成功"),
                        self.tr("音频文件已导入"),
                        duration=INFOBAR_DURATION_SUCCESS,
                        parent=self,
                    )
                    break
