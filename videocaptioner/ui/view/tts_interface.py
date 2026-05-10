# -*- coding: utf-8 -*-

import os
import sys
from pathlib import Path
from typing import Optional

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QDropEvent
from PyQt5.QtWidgets import QApplication, QFileDialog, QHBoxLayout, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget
from qfluentwidgets import (
    BodyLabel,
    CardWidget,
    CommandBar,
    InfoBar,
    InfoBarPosition,
    LineEdit,
    PrimaryPushButton,
    ProgressBar,
    PushButton,
    SegmentedWidget,
    TitleLabel,
)
from qfluentwidgets import FluentIcon as FIF

from videocaptioner.core.constant import (
    INFOBAR_DURATION_ERROR,
    INFOBAR_DURATION_SUCCESS,
)
from videocaptioner.core.utils.tts_utils import (
    merge_audio_by_subtitle,
    subtitle_to_speech,
)
from videocaptioner.core.utils.video_utils import replace_audio_track
from videocaptioner.ui.common.signal_bus import signalBus

from videocaptioner.ui.view.tts_sub_interfaces.audio_merge_interface import AudioMergeInterface
from videocaptioner.ui.view.tts_sub_interfaces.audio_replace_interface import AudioReplaceInterface
from videocaptioner.ui.view.tts_sub_interfaces.text_to_speech_interface import TextToSpeechInterface


class TTSInterface(QWidget):
    """TTS 主界面，包含文本转语音、音频合并和音轨替换三个子界面"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("TTSInterface")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setup_ui()
        self.setup_style()
        self.setup_signals()

    def setup_ui(self):
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setSpacing(20)
        self.main_layout.setContentsMargins(30, 10, 30, 30)

        # 标题
        self.title_label = TitleLabel(self.tr("字幕配音与音轨处理"), self)
        self.main_layout.addWidget(self.title_label)

        # 分段控件
        self.pivot = SegmentedWidget(self)
        self.pivot.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)

        # 堆叠控件
        self.stacked_widget = QStackedWidget(self)

        # 添加子界面
        self.text_to_speech_interface = TextToSpeechInterface(self)
        self.audio_merge_interface = AudioMergeInterface(self)
        self.audio_replace_interface = AudioReplaceInterface(self)

        self.addSubInterface(
            self.text_to_speech_interface,
            "TextToSpeechInterface",
            self.tr("文本转语音"),
        )
        self.addSubInterface(
            self.audio_merge_interface,
            "AudioMergeInterface",
            self.tr("音频合并"),
        )
        self.addSubInterface(
            self.audio_replace_interface,
            "AudioReplaceInterface",
            self.tr("音轨替换"),
        )

        self.main_layout.addWidget(self.pivot)
        self.main_layout.addWidget(self.stacked_widget)
        self.stacked_widget.setCurrentWidget(self.text_to_speech_interface)
        self.pivot.setCurrentItem("TextToSpeechInterface")

    def setup_style(self):
        self.setStyleSheet(
            """
            TTSInterface{background: white}
        """
        )

    def setup_signals(self):
        self.stacked_widget.currentChanged.connect(self.on_current_index_changed)

        # 连接子界面的信号
        self.text_to_speech_interface.audio_files_generated.connect(self.on_audio_files_generated)
        self.audio_merge_interface.merge_finished.connect(self.on_merge_finished)

    def addSubInterface(self, widget, objectName, text):
        widget.setObjectName(objectName)
        self.stacked_widget.addWidget(widget)
        self.pivot.addItem(
            routeKey=objectName,
            text=text,
            onClick=lambda: self.stacked_widget.setCurrentWidget(widget),
        )

    def on_current_index_changed(self, index):
        widget = self.stacked_widget.widget(index)
        if widget:
            self.pivot.setCurrentItem(widget.objectName())

    def on_audio_files_generated(self, audio_files, output_dir):
        """当文本转语音生成音频文件时，自动切换到音频合并界面"""
        self.audio_merge_interface.set_audio_files(audio_files, output_dir)
        self.stacked_widget.setCurrentWidget(self.audio_merge_interface)
        self.pivot.setCurrentItem("AudioMergeInterface")

    def on_merge_finished(self, merged_audio_path):
        """当音频合并完成时，自动切换到音轨替换界面"""
        self.audio_replace_interface.set_audio_file(merged_audio_path)
        self.stacked_widget.setCurrentWidget(self.audio_replace_interface)
        self.pivot.setCurrentItem("AudioReplaceInterface")

    def closeEvent(self, event):
        self.text_to_speech_interface.close()
        self.audio_merge_interface.close()
        self.audio_replace_interface.close()
        super().closeEvent(event)
