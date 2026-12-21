"""Playback for Simple Folder Gallery."""
import bisect
import threading
from PIL import Image
from PySide6.QtCore import QObject, QSize, QTimer, QUrl, Qt, Signal
from PySide6.QtGui import QIcon, QImage, QKeySequence, QPixmap, QShortcut
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoSink
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSizePolicy, QSlider, QWidget
from contextlib import ExitStack
from metadata import ROOT
from sfg import media


class AnimationSession(QObject):
    ready = Signal(object, object)
    frame = Signal(int, int, QImage)
    failed = Signal(str)

    def __init__(self, path):
        super().__init__()
        self.path = path
        self.condition = threading.Condition()
        self.cancelled = False
        self.request = None

    def start(self):
        threading.Thread(target=self.run, daemon=True).start()

    def stop(self):
        with self.condition:
            self.cancelled = True
            self.condition.notify_all()

    def seek(self, serial, index):
        with self.condition:
            self.request = (serial, index)
            self.condition.notify_all()

    def run(self):
        try:
            with ExitStack() as stack:
                source = stack.enter_context(Image.open(self.path))
                first = int(bool(source.info.get('default_image', False)))
                count = getattr(source, 'n_frames', 1)
                if count - first < 2:
                    self.ready.emit([], [])
                    return
                durations = []
                for index in range(first, count):
                    if self.cancelled:
                        return
                    source.seek(index)
                    durations.append(max(10, int(source.info.get('duration', 100) or 100)))
                starts = [0]
                for duration in durations:
                    starts.append(starts[-1] + duration)
                if self.cancelled:
                    return
                # Start playback with a fresh decoder, independent of the timing scan.
                stack.close()
                source = stack.enter_context(Image.open(self.path))
                self.ready.emit(durations, starts)
                while True:
                    with self.condition:
                        self.condition.wait_for(lambda: self.cancelled or self.request is not None)
                        if self.cancelled:
                            return
                        serial, index = self.request
                        self.request = None
                    target = index + first
                    # Reopen for backward seeks instead of relying on decoder rewind state.
                    if target < source.tell():
                        stack.close()
                        source = stack.enter_context(Image.open(self.path))
                    source.seek(target)
                    image = media.rgba_image(source)
                    if not self.cancelled:
                        self.frame.emit(serial, index, image)
        except Exception as exc:
            if not self.cancelled:
                self.failed.emit(str(exc))


class PlaybackMixin:
    """Main-window operations for playback; state is owned by Window."""

    def init_playback(self, root, layout):
        self.video = None
        self.video_sink = None
        self.video_audio = None
        self.volume = max(0, min(100, self.settings.value('video/volume', 100, type=int)))
        self.muted = self.settings.value('video/muted', False, type=bool)
        self.animation = None
        self.animation_durations = []
        self.animation_starts = []
        self.animation_index = 0
        self.animation_serial = 0
        self.animation_waiting = False
        self.animation_playing = False
        self.animation_timer = QTimer(self)
        self.animation_timer.setSingleShot(True)
        self.animation_timer.timeout.connect(self.animation_tick)
        self.playback_bar = QWidget(root)
        playback = QHBoxLayout(self.playback_bar)
        playback.setContentsMargins(0, 0, 0, 0)
        self.play_button = QPushButton()
        self.restart_button = QPushButton()
        self.restart_button.setIcon(self.playback_icon("restart"))
        self.restart_button.setToolTip('Restart')
        self.restart_button.setAccessibleName('Restart')
        self.timeline = QSlider(Qt.Orientation.Horizontal)
        self.time_label = QLabel('0:00 / 0:00')
        self.loop_button = QPushButton()
        self.loop_button.setToolTip('Loop playback')
        self.loop_button.setAccessibleName('Loop playback')
        self.update_play_button()
        for button in (self.play_button, self.restart_button, self.loop_button):
            button.setIconSize(QSize(18, 18))
            button.setFixedWidth(30)
        # Keep the native Fusion button geometry identical in both loop states.
        button_height = self.play_button.sizeHint().height()
        for button in (self.play_button, self.restart_button, self.loop_button):
            button.setFixedHeight(button_height)
        self.loop_button.setCheckable(True)
        self.loop_button.toggled.connect(self.update_loop_icon)
        self.loop_button.toggled.connect(self.update_video_loop)
        self.loop_button.setChecked(True)
        for widget in (self.play_button, self.restart_button, self.timeline, self.time_label, self.loop_button):
            playback.addWidget(widget)
            widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.mute_button = QPushButton()
        self.mute_button.setFixedSize(30, button_height)
        self.mute_button.setIconSize(QSize(18, 18))
        self.mute_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.mute_button.clicked.connect(self.toggle_mute)
        self.volume_slider = QSlider(Qt.Orientation.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setFixedWidth(75)
        self.volume_slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.volume_slider.setValue(self.volume)
        self.volume_slider.valueChanged.connect(self.set_volume)
        playback.addWidget(self.mute_button)
        playback.addWidget(self.volume_slider)
        self.update_volume_controls()
        self.volume_shortcuts = []
        self.playback_bar.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        layout.addWidget(self.playback_bar)
        self.playback_bar.hide()
        self.play_button.clicked.connect(self.toggle_animation)
        self.restart_button.clicked.connect(self.restart_media)
        self.timeline.valueChanged.connect(self.seek_animation)
        self.timeline.sliderPressed.connect(self.animation_timer.stop)
        self.timeline.sliderReleased.connect(self.resume_animation_timer)
        self.animation_shortcuts = []
        self.refresh_animation_shortcuts()

    def refresh_animation_shortcuts(self):
        for shortcut in self.volume_shortcuts:
            shortcut.setEnabled(False)
            shortcut.deleteLater()
        self.volume_shortcuts = []
        for key, delta in (('volume_up', 5), ('volume_down', -5)):
            value = self.bindings[key]
            if value:
                shortcut = QShortcut(QKeySequence(int(value[4:])), self)
                shortcut.setAutoRepeat(True)
                shortcut.activated.connect(lambda d=delta: self.set_volume(self.volume + d))
                self.volume_shortcuts.append(shortcut)
        for shortcut in self.animation_shortcuts:
            shortcut.setEnabled(False)
            shortcut.deleteLater()
        self.animation_shortcuts = []
        for key, callback in (('play', self.toggle_animation),
                              ('prev_frame', lambda: self.step_animation(-1)),
                              ('next_frame', lambda: self.step_animation(1))):
            value = self.bindings.get(key, '')
            if value.startswith('Key:'):
                shortcut = QShortcut(QKeySequence(int(value[4:])), self)
                shortcut.setAutoRepeat(False)
                shortcut.activated.connect(callback)
                self.animation_shortcuts.append(shortcut)
        self.mute_shortcut = None
        value = self.bindings.get('mute', '')
        if value.startswith('Key:'):
            self.mute_shortcut = QShortcut(QKeySequence(int(value[4:])), self)
            self.mute_shortcut.setAutoRepeat(False)
            self.mute_shortcut.activated.connect(self.toggle_mute)
            self.animation_shortcuts.append(self.mute_shortcut)
        self.sync_playback_bar()

    def update_play_button(self):
        playing = self.video.playbackState() == QMediaPlayer.PlaybackState.PlayingState if self.video is not None else self.animation_playing
        self.play_button.setIcon(self.playback_icon("pause" if playing else "play"))
        label = 'Pause' if playing else 'Play'
        self.play_button.setToolTip(label)
        self.play_button.setAccessibleName(label)

    def playback_icon(self, kind):
        names = {'play': 'play', 'pause': 'pause', 'restart': 'skip-back'}
        return self.media_icon(names[kind])

    def update_loop_icon(self, enabled):
        self.loop_button.setIcon(self.media_icon('repeat' if enabled else 'repeat-off'))

    def media_icon(self, name):
        if not hasattr(self, '_media_icons'):
            self._media_icons = {}
        if name not in self._media_icons:
            self._media_icons[name] = QIcon(str(ROOT / 'assets' / 'icons' / (name + '.svg')))
        return self._media_icons[name]

    def sync_playback_bar(self):
        active = (bool(self.animation_durations) or self.video is not None) and not self.fixed_mode
        self.playback_bar.setVisible(active and not self.gallery.fullscreen)
        for shortcut in self.animation_shortcuts:
            shortcut.setEnabled(active)
        video_active = self.video is not None and not self.fixed_mode
        if self.mute_shortcut is not None:
            self.mute_shortcut.setEnabled(video_active)
        for shortcut in self.volume_shortcuts:
            shortcut.setEnabled(video_active)
        self.mute_button.setVisible(video_active)
        self.volume_slider.setVisible(video_active)

    def stop_animation(self):
        self.stop_video()
        self.animation_timer.stop()
        if self.animation is not None:
            self.animation.stop()
            self.video = None
        self.video_sink = None
        self.video_audio = None
        self.volume = max(0, min(100, self.settings.value('video/volume', 100, type=int)))
        self.muted = self.settings.value('video/muted', False, type=bool)
        self.animation = None
        self.animation_durations = []
        self.animation_playing = False
        self.animation_waiting = False
        self.sync_playback_bar()

    def start_animation(self, path):
        session = AnimationSession(path)
        self.animation = session
        session.ready.connect(self.animation_ready, Qt.ConnectionType.QueuedConnection)
        session.frame.connect(self.animation_frame, Qt.ConnectionType.QueuedConnection)
        session.failed.connect(self.animation_failed, Qt.ConnectionType.QueuedConnection)
        session.start()

    def animation_ready(self, durations, starts):
        if self.sender() is not self.animation or not durations:
            return
        self.animation_durations = durations
        self.animation_starts = starts
        self.animation_playing = True
        self.loop_button.setChecked(True)
        self.timeline.blockSignals(True)
        self.timeline.setRange(0, min(starts[-1], 2147483647))
        self.timeline.setValue(0)
        self.timeline.blockSignals(False)
        self.update_play_button()
        self.sync_playback_bar()
        self.request_animation_frame(0)

    def animation_failed(self, message):
        if self.sender() is self.animation:
            self.stop_animation()
            self.status.setToolTip('Animation decoding failed: ' + message)
            if self.pages:
                self.record_issue(self.pages[self.index].path, 'Animation decoding failed: ' + message)

    def request_animation_frame(self, index):
        if not self.animation_durations:
            return
        self.animation_timer.stop()
        self.animation_serial += 1
        self.animation_waiting = True
        self.animation.seek(self.animation_serial, index)

    def animation_frame(self, serial, index, image):
        if self.sender() is not self.animation or serial != self.animation_serial:
            return
        self.animation_waiting = False
        self.animation_index = index
        self.gallery.pix = QPixmap.fromImage(image)
        self.gallery.invalidate()
        self.update_resize_limits()
        elapsed = self.animation_starts[index]
        self.timeline.blockSignals(True)
        if not self.timeline.isSliderDown():
            self.timeline.setValue(elapsed)
        self.timeline.blockSignals(False)
        def stamp(ms):
            return f'{ms // 60000}:{ms // 1000 % 60:02d}'
        self.time_label.setText(f'{stamp(elapsed)} / {stamp(self.animation_starts[-1])}')
        self.resume_animation_timer()

    def resume_animation_timer(self):
        if self.animation_durations and self.animation_playing and not self.animation_waiting and not self.timeline.isSliderDown():
            self.animation_timer.start(self.animation_durations[self.animation_index])

    def animation_tick(self):
        if not self.animation_playing or not self.animation_durations:
            return
        index = self.animation_index + 1
        if index == len(self.animation_durations):
            if not self.loop_button.isChecked():
                self.animation_playing = False
                self.update_play_button()
                self.timeline.blockSignals(True)
                self.timeline.setValue(self.timeline.maximum())
                self.timeline.blockSignals(False)
                return
            index = 0
        self.request_animation_frame(index)

    def toggle_animation(self):
        if self.video is not None and not self.fixed_mode:
            if self.video.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
                self.video.pause()
            else:
                if self.video.mediaStatus() == QMediaPlayer.MediaStatus.EndOfMedia:
                    self.video.setPosition(0)
                self.video.play()
            return
        if self.fixed_mode or not self.animation_durations:
            return
        self.animation_playing = not self.animation_playing
        self.update_play_button()
        if not self.animation_playing:
            self.animation_timer.stop()
        elif self.animation_index == len(self.animation_durations) - 1 and not self.loop_button.isChecked():
            self.request_animation_frame(0)
        else:
            self.resume_animation_timer()

    def seek_animation(self, ms):
        if self.video is not None:
            self.video.setPosition(ms)
            return
        if self.animation_durations:
            index = min(len(self.animation_durations) - 1, bisect.bisect_right(self.animation_starts, ms) - 1)
            self.request_animation_frame(index)

    def step_animation(self, direction):
        if self.video is not None:
            if not self.fixed_mode and self.video.playbackState() != QMediaPlayer.PlaybackState.PlayingState:
                self.video.pause()
                self.video.setPosition(max(0, min(self.video.duration(), self.video.position() + direction * self.video_frame_ms)))
            return
        if not self.fixed_mode and self.animation_durations and not self.animation_playing:
            self.request_animation_frame(max(0, min(len(self.animation_durations) - 1, self.animation_index + direction)))

    def update_volume_controls(self):
        self.mute_button.setIcon(self.media_icon('volume-off' if self.muted else 'volume-on'))
        self.mute_button.setToolTip('Unmute' if self.muted else 'Mute')
        self.volume_slider.setToolTip(f'Volume: {self.volume}%')

    def set_volume(self, value):
        self.volume = max(0, min(100, value))
        self.volume_slider.blockSignals(True)
        self.volume_slider.setValue(self.volume)
        self.volume_slider.blockSignals(False)
        if self.video_audio is not None:
            self.video_audio.setVolume(self.volume / 100)
        self.settings.setValue('video/volume', self.volume)
        self.update_volume_controls()

    def toggle_mute(self):
        if self.video is None or self.fixed_mode:
            return
        self.muted = not self.muted
        self.video_audio.setMuted(self.muted)
        self.settings.setValue('video/muted', self.muted)
        self.update_volume_controls()

    def update_video_loop(self, enabled):
        if self.video is not None:
            self.video.setLoops(-1 if enabled else 1)

    def restart_media(self):
        if self.video is not None:
            self.video.setPosition(0)
        else:
            self.request_animation_frame(0)

    def start_video(self, path):
        player = QMediaPlayer(self)
        self.video = player
        self.video_frame_ms = 40
        self.video_audio = QAudioOutput(player)
        self.video_audio.setVolume(self.volume / 100)
        self.video_audio.setMuted(self.muted)
        self.video_sink = QVideoSink(player)
        player.setAudioOutput(self.video_audio)
        player.setVideoOutput(self.video_sink)
        self.video_sink.videoFrameChanged.connect(self.video_frame)
        player.positionChanged.connect(self.video_position)
        player.durationChanged.connect(self.video_duration)
        player.playbackStateChanged.connect(self.video_state)
        player.errorOccurred.connect(self.video_error)
        self.loop_button.setChecked(True)
        self.update_video_loop(True)
        self.timeline.blockSignals(True)
        self.timeline.setRange(0, 0)
        self.timeline.blockSignals(False)
        self.time_label.setText('0:00 / 0:00')
        self.sync_playback_bar()
        self.update_image_actions()
        player.setSource(QUrl.fromLocalFile(str(path)))
        player.play()

    def stop_video(self):
        player = self.video
        if player is None:
            return
        self.video = None
        self.video_sink = None
        self.video_audio = None
        player.stop()
        player.setSource(QUrl())
        player.deleteLater()

    def video_frame(self, frame):
        if self.sender() is not self.video_sink or not frame.isValid():
            return
        image = frame.toImage()
        if image.isNull():
            return
        if frame.endTime() > frame.startTime() >= 0:
            self.video_frame_ms = max(1, round((frame.endTime() - frame.startTime()) / 1000))
        first = self.gallery.pix.isNull()
        self.gallery.pix = QPixmap.fromImage(image)
        self.gallery.invalidate()
        if first:
            self.update_resize_limits()

    def video_position(self, position):
        if self.sender() is not self.video:
            return
        self.timeline.blockSignals(True)
        if not self.timeline.isSliderDown():
            self.timeline.setValue(min(position, self.timeline.maximum()))
        self.timeline.blockSignals(False)
        def stamp(ms):
            return f'{ms // 60000}:{ms // 1000 % 60:02d}'
        self.time_label.setText(f'{stamp(position)} / {stamp(self.video.duration())}')

    def video_duration(self, duration):
        if self.sender() is self.video:
            self.timeline.blockSignals(True)
            self.timeline.setRange(0, min(duration, 2147483647))
            self.timeline.blockSignals(False)
            self.video_position(self.video.position())

    def video_state(self, state):
        if self.sender() is self.video:
            self.update_play_button()

    def video_error(self, error, message):
        if self.sender() is self.video:
            self.gallery.error = 'Video playback failed: ' + message
            self.gallery.invalidate()
            self.status.setToolTip(message)
            if self.pages:
                self.record_issue(self.pages[self.index].path, message or "Video playback failed.")

