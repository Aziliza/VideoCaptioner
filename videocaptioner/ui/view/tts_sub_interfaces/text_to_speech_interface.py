# -*- coding: utf-8 -*-

import os
from pathlib import Path
from typing import List

from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtGui import QDropEvent
from PyQt5.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QMessageBox,
    QSplitter,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)
from qfluentwidgets import (
    Action,
    BodyLabel,
    CardWidget,
    CommandBar,
    ComboBox,
    DoubleSpinBox,
    InfoBar,
    InfoBarPosition,
    LineEdit,
    PrimaryPushButton,
    ProgressBar,
    PushButton,
    RoundMenu,
    SpinBox,
    SwitchButton,
    TitleLabel,
    ToolTipFilter,
    ToolTipPosition,
)
from qfluentwidgets import FluentIcon as FIF

from videocaptioner.core.constant import (
    INFOBAR_DURATION_ERROR,
    INFOBAR_DURATION_SUCCESS,
    INFOBAR_DURATION_WARNING,
)
from videocaptioner.core.entities import SupportedSubtitleFormats
from videocaptioner.core.utils.platform_utils import open_folder
from videocaptioner.core.utils.tts_utils import subtitle_to_speech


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


class TextToSpeechInterface(QWidget):
    """文本转语音界面"""

    audio_files_generated = pyqtSignal(list, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("TextToSpeechInterface")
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
        self.title_label = TitleLabel(self.tr("文本转语音"), self)
        title_layout.addWidget(self.title_label)
        title_layout.addStretch()
        self.main_layout.addLayout(title_layout)

        # 创建分割器
        self.splitter = QSplitter(Qt.Horizontal, self)
        self.main_layout.addWidget(self.splitter)

        # 左侧配置卡片
        self.config_card = CardWidget(self)
        self.config_layout = QVBoxLayout(self.config_card)
        self.config_layout.setContentsMargins(20, 20, 20, 20)
        self.config_layout.setSpacing(20)

        # 字幕文件选择
        self.subtitle_layout = QHBoxLayout()
        self.subtitle_label = BodyLabel(self.tr("字幕文件"), self)
        self.subtitle_input = LineEdit(self)
        self.subtitle_input.setPlaceholderText(self.tr("选择或者拖拽字幕文件"))
        self.subtitle_input.setAcceptDrops(True)
        self.subtitle_button = PushButton(self.tr("浏览"))
        self.subtitle_layout.addWidget(self.subtitle_label)
        self.subtitle_layout.addWidget(self.subtitle_input)
        self.subtitle_layout.addWidget(self.subtitle_button)
        self.config_layout.addLayout(self.subtitle_layout)

        # 输出目录选择
        self.output_layout = QHBoxLayout()
        self.output_label = BodyLabel(self.tr("输出目录"), self)
        self.output_input = LineEdit(self)
        self.output_input.setPlaceholderText(self.tr("选择输出目录"))
        self.output_button = PushButton(self.tr("浏览"))
        self.output_layout.addWidget(self.output_label)
        self.output_layout.addWidget(self.output_input)
        self.output_layout.addWidget(self.output_button)
        self.config_layout.addLayout(self.output_layout)

        # 语音设置
        self.voice_layout = QHBoxLayout()
        self.voice_label = BodyLabel(self.tr("语音类型"), self)
        self.voice_combo = ComboBox(self)
        self.voice_combo.addItems(["冰糖", "茉莉", "苏打", "白桦"])
        self.voice_combo.setCurrentText("冰糖")
        self.voice_layout.addWidget(self.voice_label)
        self.voice_layout.addWidget(self.voice_combo)
        self.config_layout.addLayout(self.voice_layout)

        # 缓存设置
        self.cache_layout = QHBoxLayout()
        self.cache_label = BodyLabel(self.tr("启用缓存"), self)
        self.cache_switch = SwitchButton(self)
        self.cache_switch.setChecked(True)
        self.cache_layout.addWidget(self.cache_label)
        self.cache_layout.addWidget(self.cache_switch)
        self.config_layout.addLayout(self.cache_layout)

        self.config_layout.addStretch()

        # 开始合成按钮
        self.synthesize_button = PrimaryPushButton(
            self.tr("开始合成"), self, icon=FIF.PLAY
        )
        self.synthesize_button.setFixedHeight(40)
        self.config_layout.addWidget(self.synthesize_button)

        self.splitter.addWidget(self.config_card)

        # 右侧预览区域
        self.preview_card = CardWidget(self)
        self.preview_layout = QVBoxLayout(self.preview_card)
        self.preview_layout.setContentsMargins(20, 20, 20, 20)

        self.preview_title = TitleLabel(self.tr("预览区"), self)
        self.preview_layout.addWidget(self.preview_title)

        self.text_preview = QTextEdit(self)
        self.text_preview.setReadOnly(True)
        self.text_preview.setPlaceholderText(self.tr("字幕内容预览..."))
        self.preview_layout.addWidget(self.text_preview)

        self.splitter.addWidget(self.preview_card)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 2)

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
            TextToSpeechInterface{background: white}
        """
        )

    def setup_signals(self):
        self.subtitle_button.clicked.connect(self.choose_subtitle_file)
        self.output_button.clicked.connect(self.choose_output_dir)
        self.synthesize_button.clicked.connect(self.start_synthesis)

    def choose_subtitle_file(self):
        subtitle_formats = " ".join(
            f"*.{fmt.value}" for fmt in SupportedSubtitleFormats
        )
        filter_str = f"{self.tr('字幕文件')} ({subtitle_formats})"

        file_path, _ = QFileDialog.getOpenFileName(
            self, self.tr("选择字幕文件"), "", filter_str
        )
        if file_path:
            self.subtitle_input.setText(file_path)
            self.preview_subtitle(file_path)

    def preview_subtitle(self, file_path):
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()
                self.text_preview.setText(content)
        except Exception as e:
            InfoBar.warning(
                self.tr("预览失败"),
                str(e),
                duration=INFOBAR_DURATION_WARNING,
                parent=self,
            )

    def choose_output_dir(self):
        dir_path = QFileDialog.getExistingDirectory(self, self.tr("选择输出目录"))
        if dir_path:
            self.output_input.setText(dir_path)

    def start_synthesis(self):
        subtitle_file = self.subtitle_input.text()
        output_dir = self.output_input.text()

        if not subtitle_file or not output_dir:
            InfoBar.error(
                self.tr("错误"),
                self.tr("请选择字幕文件和输出目录"),
                duration=INFOBAR_DURATION_ERROR,
                position=InfoBarPosition.TOP,
                parent=self,
            )
            return

        self.synthesize_button.setEnabled(False)
        self.progress_bar.reset()
        self.progress_bar.resume()
        self.status_label.setText(self.tr("正在合成..."))

        self.tts_thread = TTSSynthesisThread(
            subtitle_file,
            output_dir,
            voice=self.voice_combo.currentText(),
            show_progress=False,
            use_cache=self.cache_switch.isChecked(),
        )
        self.tts_thread.finished.connect(self.on_synthesis_finished)
        self.tts_thread.error.connect(self.on_synthesis_error)
        self.tts_thread.start()

    def on_synthesis_finished(self, audio_files, output_dir):
        self.synthesize_button.setEnabled(True)
        self.progress_bar.setValue(100)
        self.status_label.setText(self.tr("合成完成"))

        InfoBar.success(
            self.tr("成功"),
            self.tr(f"已生成 {len(audio_files)} 个音频文件"),
            duration=INFOBAR_DURATION_SUCCESS,
            position=InfoBarPosition.TOP,
            parent=self,
        )

        # 发射信号
        self.audio_files_generated.emit(audio_files, output_dir)

        # 打开输出文件夹
        open_folder(output_dir)

    def on_synthesis_error(self, error):
        self.synthesize_button.setEnabled(True)
        self.progress_bar.error()
        self.status_label.setText(self.tr("合成失败"))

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
                if file_ext in {fmt.value for fmt in SupportedSubtitleFormats}:
                    self.subtitle_input.setText(file_path)
                    self.preview_subtitle(file_path)
                    InfoBar.success(
                        self.tr("导入成功"),
                        self.tr("字幕文件已导入"),
                        duration=INFOBAR_DURATION_SUCCESS,
                        parent=self,
                    )
                    break
