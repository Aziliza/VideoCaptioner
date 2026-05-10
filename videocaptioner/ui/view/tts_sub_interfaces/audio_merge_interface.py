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
    QListWidget,
    QListWidgetItem,
    QSplitter,
    QVBoxLayout,
    QWidget,
)
from qfluentwidgets import (
    Action,
    BodyLabel,
    CardWidget,
    CommandBar,
    InfoBar,
    InfoBarPosition,
    LineEdit,
    PrimaryPushButton,
    ProgressBar,
    PushButton,
    RoundMenu,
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
from videocaptioner.core.utils.tts_utils import merge_audio_by_subtitle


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


class AudioMergeInterface(QWidget):
    """音频合并界面"""

    merge_finished = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("AudioMergeInterface")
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

        # 标题
        title_layout = QHBoxLayout()
        self.title_label = TitleLabel(self.tr("音频合并"), self)
        title_layout.addWidget(self.title_label)
        title_layout.addStretch()
        self.main_layout.addLayout(title_layout)

        # 顶部命令栏
        self.command_bar = CommandBar(self)
        self._setup_command_bar()
        self.main_layout.addWidget(self.command_bar)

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
        self.subtitle_input.setPlaceholderText(self.tr("选择字幕文件（用于对齐时间轴）"))
        self.subtitle_button = PushButton(self.tr("浏览"))
        self.subtitle_layout.addWidget(self.subtitle_label)
        self.subtitle_layout.addWidget(self.subtitle_input)
        self.subtitle_layout.addWidget(self.subtitle_button)
        self.config_layout.addLayout(self.subtitle_layout)

        # 音频目录选择
        self.audio_dir_layout = QHBoxLayout()
        self.audio_dir_label = BodyLabel(self.tr("音频目录"), self)
        self.audio_dir_input = LineEdit(self)
        self.audio_dir_input.setPlaceholderText(self.tr("选择音频文件所在目录"))
        self.audio_dir_button = PushButton(self.tr("浏览"))
        self.audio_dir_layout.addWidget(self.audio_dir_label)
        self.audio_dir_layout.addWidget(self.audio_dir_input)
        self.audio_dir_layout.addWidget(self.audio_dir_button)
        self.config_layout.addLayout(self.audio_dir_layout)

        # 输出文件
        self.output_layout = QHBoxLayout()
        self.output_label = BodyLabel(self.tr("输出文件"), self)
        self.output_input = LineEdit(self)
        self.output_input.setPlaceholderText(self.tr("默认为 audio_dir/merged_audio.mp3"))
        self.output_button = PushButton(self.tr("浏览"))
        self.output_layout.addWidget(self.output_label)
        self.output_layout.addWidget(self.output_input)
        self.output_layout.addWidget(self.output_button)
        self.config_layout.addLayout(self.output_layout)

        self.config_layout.addStretch()

        # 开始合并按钮
        self.merge_button = PrimaryPushButton(
            self.tr("开始合并"), self, icon=FIF.PLAY
        )
        self.merge_button.setFixedHeight(40)
        self.config_layout.addWidget(self.merge_button)

        self.splitter.addWidget(self.config_card)

        # 右侧音频列表
        self.audio_list_card = CardWidget(self)
        self.audio_list_layout = QVBoxLayout(self.audio_list_card)
        self.audio_list_layout.setContentsMargins(20, 20, 20, 20)

        self.list_title = TitleLabel(self.tr("音频文件列表"), self)
        self.audio_list_layout.addWidget(self.list_title)

        self.audio_list_widget = QListWidget(self)
        self.audio_list_widget.setStyleSheet(
            """
            QListWidget {
                background-color: transparent;
                border: 1px solid rgba(0, 0, 0, 0.1);
                border-radius: 8px;
            }
            QListWidget::item {
                padding: 8px;
                border-bottom: 1px solid rgba(0, 0, 0, 0.05);
            }
            QListWidget::item:selected {
                background-color: rgba(0, 150, 136, 0.2);
                color: black;
            }
        """
        )
        self.audio_list_layout.addWidget(self.audio_list_widget)

        self.splitter.addWidget(self.audio_list_card)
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

    def _setup_command_bar(self):
        """设置顶部命令栏"""
        # 添加上移按钮
        move_up_action = Action(
            FIF.UP,
            self.tr("上移"),
            triggered=self.move_selected_up,
        )
        self.command_bar.addAction(move_up_action)

        # 添加下移按钮
        move_down_action = Action(
            FIF.DOWN,
            self.tr("下移"),
            triggered=self.move_selected_down,
        )
        self.command_bar.addAction(move_down_action)

        self.command_bar.addSeparator()

        # 添加删除按钮
        delete_action = Action(
            FIF.DELETE,
            self.tr("删除"),
            triggered=self.remove_selected,
        )
        self.command_bar.addAction(delete_action)

        self.command_bar.addSeparator()

        # 添加清空按钮
        clear_action = Action(
            FIF.CANCEL,
            self.tr("清空"),
            triggered=self.clear_list,
        )
        self.command_bar.addAction(clear_action)

    def setup_style(self):
        self.setStyleSheet(
            """
            AudioMergeInterface{background: white}
        """
        )

    def setup_signals(self):
        self.subtitle_button.clicked.connect(self.choose_subtitle_file)
        self.audio_dir_button.clicked.connect(self.choose_audio_dir)
        self.output_button.clicked.connect(self.choose_output_file)
        self.merge_button.clicked.connect(self.start_merge)

    def move_selected_up(self):
        current_row = self.audio_list_widget.currentRow()
        if current_row > 0:
            item = self.audio_list_widget.takeItem(current_row)
            self.audio_list_widget.insertItem(current_row - 1, item)
            self.audio_list_widget.setCurrentRow(current_row - 1)

            # 更新内部列表
            if current_row - 1 < len(self.audio_files):
                self.audio_files[current_row], self.audio_files[current_row - 1] = (
                    self.audio_files[current_row - 1],
                    self.audio_files[current_row],
                )

    def move_selected_down(self):
        current_row = self.audio_list_widget.currentRow()
        if current_row < self.audio_list_widget.count() - 1:
            item = self.audio_list_widget.takeItem(current_row)
            self.audio_list_widget.insertItem(current_row + 1, item)
            self.audio_list_widget.setCurrentRow(current_row + 1)

            # 更新内部列表
            if current_row + 1 < len(self.audio_files):
                self.audio_files[current_row], self.audio_files[current_row + 1] = (
                    self.audio_files[current_row + 1],
                    self.audio_files[current_row],
                )

    def remove_selected(self):
        current_row = self.audio_list_widget.currentRow()
        if current_row >= 0:
            self.audio_list_widget.takeItem(current_row)
            if current_row < len(self.audio_files):
                self.audio_files.pop(current_row)

    def clear_list(self):
        self.audio_list_widget.clear()
        self.audio_files = []

    def set_audio_files(self, audio_files: List[str], audio_dir: str):
        """设置音频文件列表"""
        self.audio_files = audio_files
        self.audio_dir = audio_dir
        self.audio_dir_input.setText(audio_dir)
        self.audio_list_widget.clear()

        for file in audio_files:
            item = QListWidgetItem(Path(file).name)
            item.setData(Qt.UserRole, file)
            self.audio_list_widget.addItem(item)

        # 如果是从上一步过来的，尝试自动查找字幕文件
        if not self.subtitle_input.text():
            srt_file = Path(audio_dir).parent / "*.srt"
            import glob

            srt_files = glob.glob(str(Path(audio_dir).parent / "*.srt"))
            if srt_files:
                self.subtitle_input.setText(srt_files[0])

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

    def choose_audio_dir(self):
        dir_path = QFileDialog.getExistingDirectory(self, self.tr("选择音频目录"))
        if dir_path:
            self.audio_dir_input.setText(dir_path)
            self.scan_audio_files(dir_path)

    def scan_audio_files(self, dir_path):
        """扫描目录中的音频文件"""
        audio_exts = [".mp3", ".wav", ".m4a", ".flac"]
        self.audio_files = []
        self.audio_list_widget.clear()

        for file in os.listdir(dir_path):
            ext = os.path.splitext(file)[1].lower()
            if ext in audio_exts:
                file_path = os.path.join(dir_path, file)
                self.audio_files.append(file_path)
                item = QListWidgetItem(Path(file).name)
                item.setData(Qt.UserRole, file_path)
                self.audio_list_widget.addItem(item)

        self.audio_dir = dir_path

    def choose_output_file(self):
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            self.tr("保存合并后的音频"),
            "",
            "MP3 Audio (*.mp3);;WAV Audio (*.wav)",
        )
        if file_path:
            self.output_input.setText(file_path)

    def start_merge(self):
        subtitle_file = self.subtitle_input.text()
        audio_dir = self.audio_dir_input.text()
        output_file = self.output_input.text() or None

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

    def on_merge_finished(self, merged_path):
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

        # 发射信号
        self.merge_finished.emit(merged_path)

        # 打开输出文件夹
        open_folder(os.path.dirname(merged_path))

    def on_merge_error(self, error):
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

    def dragEnterEvent(self, event):
        event.accept() if event.mimeData().hasUrls() else event.ignore()

    def dropEvent(self, event: QDropEvent):
        files = [u.toLocalFile() for u in event.mimeData().urls()]
        for file_path in files:
            if os.path.isdir(file_path):
                self.audio_dir_input.setText(file_path)
                self.scan_audio_files(file_path)
                InfoBar.success(
                    self.tr("导入成功"),
                    self.tr("已扫描音频目录"),
                    duration=INFOBAR_DURATION_SUCCESS,
                    parent=self,
                )
            elif os.path.isfile(file_path):
                file_ext = os.path.splitext(file_path)[1][1:].lower()
                if file_ext in {fmt.value for fmt in SupportedSubtitleFormats}:
                    self.subtitle_input.setText(file_path)
                    InfoBar.success(
                        self.tr("导入成功"),
                        self.tr("字幕文件已导入"),
                        duration=INFOBAR_DURATION_SUCCESS,
                        parent=self,
                    )
                    break
