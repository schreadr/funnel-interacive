"""
Interactive Funnel Algorithm Application (High-Resolution White Theme).
Allows users to draw a polygon, view automatic triangulation,
place start (S) and target (T) points, view the dual tree of the triangulation,
and step through the Funnel Algorithm with thick funnel boundaries and a thin path line.

Features high-DPI crisp vector rendering, smooth anti-aliased geometry,
resolution scaling, fullscreen toggle (F / F11), and calm status messages.
"""

from __future__ import annotations
import sys
import os
import math
import argparse
import pygame
import pygame.gfxdraw
from typing import List, Tuple, Optional
from geometry import (
    Point, is_simple_polygon, is_point_in_polygon,
    triangulate_ear_clipping, find_triangle_containing_point,
    find_triangle_corridor, extract_portals, dist, dist_sq, EPSILON,
    segments_intersect, get_dual_tree, get_dual_corridor_path
)
from funnel import FunnelAlgorithm, FunnelState
from export_utils import StepRecorder, save_canvas_screenshot, generate_grid_plot

# Enable SDL high-DPI scaling hints with crisp nearest filtering (no linear blur)
os.environ["SDL_HINT_VIDEO_HIGHDPI_DISABLED"] = "0"
os.environ["SDL_HINT_RENDER_SCALE_QUALITY"] = "0"

# --- Color Palette (Digesting Duck Inspired High-Contrast White Theme) ---
COLOR_BG = (255, 255, 255)              # Pure white canvas
COLOR_PANEL_BG = (248, 249, 251)        # Clean off-white panel bar
COLOR_PANEL_BORDER = (222, 226, 230)    # Soft gray separator line
COLOR_TEXT_PRIMARY = (20, 24, 33)       # Deep charcoal text (maximum contrast)
COLOR_TEXT_SECONDARY = (100, 108, 118)  # Muted secondary text
COLOR_TEXT_ACCENT = (13, 110, 253)      # Royal blue highlight
COLOR_TEXT_WARN = (220, 53, 69)         # Error red

COLOR_POLY_EDGE = (71, 85, 105)         # Neutral slate gray polygon outline
COLOR_POLY_FILL = (244, 246, 249)       # Crisp ultra-light slate interior
COLOR_VERTEX = (100, 116, 139)          # Subtle slate vertex dots
COLOR_RUBBER_BAND = (96, 165, 250)      # Sky blue dynamic mouse line

COLOR_TRI_DIAG = (17, 24, 39)           # Black dotted lines for all chords
COLOR_CORRIDOR_FILL = (229, 235, 243)   # Subtle cool-gray corridor triangles
COLOR_PORTAL_HIGHLIGHT = (254, 240, 138) # Soft bright yellow highlight for inactive portals
COLOR_ACTIVE_PORTAL = (250, 204, 21)    # Vivid yellow highlight for portals / active portal

# Dual Tree Colors (Green: solid green for corridor path, dotted green for rest)
COLOR_DUAL_NODE = (34, 197, 94)         # Medium green centroid nodes
COLOR_DUAL_EDGE = (74, 222, 128)        # Soft green dotted dual tree edges
COLOR_DUAL_PATH = (21, 128, 61)         # Rich dark green solid corridor path in dual tree

# Funnel Colors (Blue Left, Red Right, Yellow Apex, Grey S/T, Black shortest path)
COLOR_START = (107, 114, 128)           # Grey for S
COLOR_TARGET = (107, 114, 128)          # Grey for T
COLOR_APEX = (250, 204, 21)             # Vivid yellow for apex
COLOR_APEX_BORDER = (30, 41, 59)        # Dark outline around yellow apex for crisp contrast
COLOR_LEFT_FUNNEL = (37, 99, 235)       # Bold royal blue for left funnel edge
COLOR_RIGHT_FUNNEL = (220, 38, 38)      # Bold crimson red for right funnel edge
COLOR_PATH = (17, 24, 39)               # Black shortest path while running
COLOR_PATH_FINAL = (17, 24, 39)         # Keep final shortest path black
COLOR_CROSSING_POINT = (250, 204, 21)   # Yellow highlight marker at crossed corner

# Application States
STATE_DRAW_POLYGON = "DRAW_POLYGON"
STATE_SELECT_START = "SELECT_START"
STATE_SELECT_TARGET = "SELECT_TARGET"
STATE_SHOW_POLYGON = "SHOW_POLYGON"
STATE_SHOW_TRIANGULATION = "SHOW_TRIANGULATION"
STATE_SHOW_DUAL_TREE = "SHOW_DUAL_TREE"
STATE_SHOW_PORTALS = "SHOW_PORTALS"
STATE_STEPPING = "STEPPING"
STATE_FINISHED = "FINISHED"
STATE_PROMPT_COLUMNS = "PROMPT_COLUMNS"

RESOLUTION_PRESETS = [
    (1280, 720),
    (1600, 900),
    (1920, 1080),
    (2560, 1440),
    (3840, 2160),
]


def draw_aa_circle(surface: pygame.Surface, color: Tuple[int, ...], center: Point, radius: float):
    """Draws a smooth anti-aliased filled circle."""
    x, y, r = int(round(center[0])), int(round(center[1])), int(round(radius))
    if r <= 0:
        return
    c = (color[0], color[1], color[2], 255 if len(color) < 4 else color[3])
    pygame.gfxdraw.filled_circle(surface, x, y, r, c)
    pygame.gfxdraw.aacircle(surface, x, y, r, c)


def draw_aa_line(surface: pygame.Surface, color: Tuple[int, ...], p1: Point, p2: Point, width: float = 1.0):
    """Draws a smooth anti-aliased line segment with sub-pixel thickness and rounded caps."""
    x1, y1 = float(p1[0]), float(p1[1])
    x2, y2 = float(p2[0]), float(p2[1])
    dx = x2 - x1
    dy = y2 - y1
    length = math.hypot(dx, dy)
    if length < 1e-4:
        return

    c = (color[0], color[1], color[2], 255 if len(color) < 4 else color[3])
    if width <= 1.2:
        pygame.draw.aaline(surface, c, (int(round(x1)), int(round(y1))), (int(round(x2)), int(round(y2))))
        return

    # Normal vector for perpendicular offset
    half_w = width * 0.5
    nx = -dy / length * half_w
    ny = dx / length * half_w

    pts = [
        (int(round(x1 + nx)), int(round(y1 + ny))),
        (int(round(x2 + nx)), int(round(y2 + ny))),
        (int(round(x2 - nx)), int(round(y2 - ny))),
        (int(round(x1 - nx)), int(round(y1 - ny))),
    ]

    pygame.gfxdraw.filled_polygon(surface, pts, c)
    pygame.gfxdraw.aapolygon(surface, pts, c)

    r = int(round(half_w))
    if r >= 1:
        pygame.gfxdraw.filled_circle(surface, int(round(x1)), int(round(y1)), r, c)
        pygame.gfxdraw.aacircle(surface, int(round(x1)), int(round(y1)), r, c)
        pygame.gfxdraw.filled_circle(surface, int(round(x2)), int(round(y2)), r, c)
        pygame.gfxdraw.aacircle(surface, int(round(x2)), int(round(y2)), r, c)


def draw_aa_polyline(surface: pygame.Surface, color: Tuple[int, ...], points: List[Point], width: float = 1.0):
    """Draws a smooth anti-aliased polyline."""
    if len(points) < 2:
        return
    for i in range(len(points) - 1):
        draw_aa_line(surface, color, points[i], points[i + 1], width)


def draw_dashed_aa_line(
    surface: pygame.Surface,
    color: Tuple[int, int, int],
    start_pos: Point,
    end_pos: Point,
    width: float = 1.0,
    dash_length: float = 8.0,
    space_length: float = 5.0
):
    """Draws a crisp anti-aliased dashed line between two points."""
    x1, y1 = start_pos
    x2, y2 = end_pos
    dx = x2 - x1
    dy = y2 - y1
    distance = math.hypot(dx, dy)
    if distance < 1e-4:
        return

    step_x = (dx / distance) * (dash_length + space_length)
    step_y = (dy / distance) * (dash_length + space_length)
    dash_dx = (dx / distance) * dash_length
    dash_dy = (dy / distance) * dash_length

    curr_x, curr_y = x1, y1
    dist_covered = 0.0

    while dist_covered < distance:
        seg_end_x = curr_x + dash_dx
        seg_end_y = curr_y + dash_dy
        if dist_covered + dash_length > distance:
            seg_end_x, seg_end_y = x2, y2

        draw_aa_line(surface, color, (curr_x, curr_y), (seg_end_x, seg_end_y), width)
        dist_covered += dash_length + space_length
        curr_x += step_x
        curr_y += step_y


class FunnelInteractiveApp:

    def __init__(
        self,
        width: int = 1920,
        height: int = 1080,
        fullscreen: bool = False,
        record_mode: bool = True,
        screenshot_folder: Optional[str] = None,
        default_cols: Optional[int] = None
    ):
        pygame.init()
        pygame.display.set_caption("Funnel Algorithm")

        self.fullscreen = fullscreen
        self.width = width
        self.height = height

        if self.fullscreen:
            self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
            self.width, self.height = self.screen.get_size()
        else:
            self.screen = pygame.display.set_mode((self.width, self.height), pygame.RESIZABLE)

        self.clock = pygame.time.Clock()
        self._update_scale_and_fonts()

        # Step Recording & Screenshot Mode (Direct Recording)
        self.record_mode = record_mode
        self.recorder = StepRecorder(base_folder=screenshot_folder, auto_record=record_mode)
        self.default_cols = default_cols
        self.columns_input_str = str(default_cols if default_cols else 4)
        self.prev_state_before_export = STATE_FINISHED

        # State Variables
        self.state = STATE_DRAW_POLYGON
        self.vertices: List[Point] = []
        self.ccw_poly: List[Point] = []
        self.triangles: List[Tuple[int, int, int]] = []
        self.diagonals: List[Tuple[Point, Point]] = []

        self.start_point: Optional[Point] = None
        self.target_point: Optional[Point] = None
        self.start_tri: Optional[int] = None
        self.target_tri: Optional[int] = None
        self.corridor: List[int] = []
        self.portals: List[Tuple[Point, Point]] = []

        # Dual Tree Variables
        self.centroids: List[Point] = []
        self.dual_edges: List[Tuple[Point, Point]] = []
        self.dual_path: List[Point] = []

        self.funnel_solver: Optional[FunnelAlgorithm] = None
        self.status_message = "Click to add polygon vertices. Right-click to close polygon."
        self.warning_message: Optional[str] = None
        self.warning_timer = 0

    def _update_scale_and_fonts(self):
        """Calculates scale factor based on current resolution and updates fonts."""
        # Scale factor normalized to 1200x800 base
        self.scale = max(1.0, min(self.width / 1200.0, self.height / 800.0))
        self.header_height = int(65 * self.scale)
        self.footer_height = int(75 * self.scale)

        font_names = ["ubuntu", "dejavusans", "liberationsans", "arial"]
        self.font_title = pygame.font.SysFont(font_names, int(20 * self.scale), bold=True)
        self.font_bold = pygame.font.SysFont(font_names, int(15 * self.scale), bold=True)
        self.font_normal = pygame.font.SysFont(font_names, int(15 * self.scale))
        self.font_small = pygame.font.SysFont(font_names, int(13 * self.scale))

    def _rescale_coordinates(self, rx: float, ry: float):
        """Proportionally rescales active geometric elements when window resolution changes."""
        if rx <= 0 or ry <= 0 or (abs(rx - 1.0) < 1e-4 and abs(ry - 1.0) < 1e-4):
            return

        self.vertices = [(p[0] * rx, p[1] * ry) for p in self.vertices]
        self.ccw_poly = [(p[0] * rx, p[1] * ry) for p in self.ccw_poly]
        self.diagonals = [((p1[0] * rx, p1[1] * ry), (p2[0] * rx, p2[1] * ry)) for p1, p2 in self.diagonals]

        if self.start_point:
            self.start_point = (self.start_point[0] * rx, self.start_point[1] * ry)
        if self.target_point:
            self.target_point = (self.target_point[0] * rx, self.target_point[1] * ry)

        if self.portals:
            self.portals = [((l[0] * rx, l[1] * ry), (r[0] * rx, r[1] * ry)) for l, r in self.portals]
        if self.centroids:
            self.centroids = [(c[0] * rx, c[1] * ry) for c in self.centroids]
        if self.dual_edges:
            self.dual_edges = [((p1[0] * rx, p1[1] * ry), (p2[0] * rx, p2[1] * ry)) for p1, p2 in self.dual_edges]
        if self.dual_path:
            self.dual_path = [(p[0] * rx, p[1] * ry) for p in self.dual_path]

        if self.funnel_solver and self.portals:
            saved_step = self.funnel_solver.current_step_index
            self.funnel_solver = FunnelAlgorithm(self.portals, ccw_poly=self.ccw_poly)
            for _ in range(saved_step):
                if not self.funnel_solver.is_finished:
                    self.funnel_solver.step_forward()

    def toggle_fullscreen(self):
        """Toggles between fullscreen native display mode and windowed mode."""
        old_w, old_h = self.width, self.height
        self.fullscreen = not self.fullscreen
        if self.fullscreen:
            self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        else:
            self.screen = pygame.display.set_mode((self.width, self.height), pygame.RESIZABLE)
        new_w, new_h = self.screen.get_size()
        if old_w > 0 and old_h > 0 and (new_w != old_w or new_h != old_h):
            self._rescale_coordinates(new_w / old_w, new_h / old_h)
        self.width, self.height = new_w, new_h
        self._update_scale_and_fonts()

    def set_resolution(self, w: int, h: int):
        """Changes window resolution and rescales geometry proportionally."""
        if not self.fullscreen:
            old_w, old_h = self.width, self.height
            if old_w > 0 and old_h > 0 and (w != old_w or h != old_h):
                self._rescale_coordinates(w / old_w, h / old_h)
            self.width = w
            self.height = h
            self.screen = pygame.display.set_mode((self.width, self.height), pygame.RESIZABLE)
            self._update_scale_and_fonts()

    def reset(self):
        """Resets the application to initial polygon drawing state."""
        self.state = STATE_DRAW_POLYGON
        self.vertices.clear()
        self.ccw_poly.clear()
        self.triangles.clear()
        self.diagonals.clear()
        self.start_point = None
        self.target_point = None
        self.start_tri = None
        self.target_tri = None
        self.corridor.clear()
        self.portals.clear()
        self.centroids.clear()
        self.dual_edges.clear()
        self.dual_path.clear()
        self.funnel_solver = None
        self.status_message = "Click to add polygon vertices. Right-click to close polygon."
        self.warning_message = None
        if self.record_mode and self.recorder:
            self.recorder.reset_session()

    def _close_polygon_and_triangulate(self):
        """Validates polygon, triangulates internally, and transitions to point selection."""
        if len(self.vertices) < 3:
            self.set_warning("A polygon must have at least 3 vertices!")
            return

        is_valid, msg = is_simple_polygon(self.vertices)
        if not is_valid:
            self.set_warning(f"Invalid polygon: {msg}")
            return

        self.ccw_poly, self.triangles, self.diagonals = triangulate_ear_clipping(self.vertices)
        self.state = STATE_SELECT_START
        self.status_message = "Polygon closed. Click inside polygon to place Start point (S)."
        self.warning_message = None

    def set_warning(self, msg: str):
        self.warning_message = msg
        self.warning_timer = pygame.time.get_ticks() + 4000

    def handle_mouse_click(self, pos: Point, button: int):
        x, y = float(pos[0]), float(pos[1])

        if self.state == STATE_PROMPT_COLUMNS:
            cx = self.width // 2
            cy = self.height // 2
            s = self.scale
            mw = int(460 * s)
            mh = int(240 * s)
            modal_rect = pygame.Rect(cx - mw // 2, cy - mh // 2, mw, mh)

            # Check click outside modal -> cancel
            if not modal_rect.collidepoint((x, y)):
                self.state = self.prev_state_before_export
                return

            # Check pill clicks (1..8)
            pill_w = int(38 * s)
            pill_h = int(38 * s)
            gap = int(10 * s)
            total_pills_w = 8 * pill_w + 7 * gap
            pills_x0 = cx - total_pills_w // 2
            pills_y = modal_rect.y + int(90 * s)

            for i in range(1, 9):
                px = pills_x0 + (i - 1) * (pill_w + gap)
                p_rect = pygame.Rect(px, pills_y, pill_w, pill_h)
                if p_rect.collidepoint((x, y)):
                    self.columns_input_str = str(i)
                    return

            # Check Export button click
            btn_y = modal_rect.y + int(165 * s)
            btn_exp_w = int(210 * s)
            btn_h = int(40 * s)
            btn_exp_rect = pygame.Rect(cx - btn_exp_w - int(10 * s), btn_y, btn_exp_w, btn_h)
            if btn_exp_rect.collidepoint((x, y)):
                self.confirm_export_grid()
                return

            # Check Cancel button click
            btn_can_w = int(120 * s)
            btn_can_rect = pygame.Rect(cx + int(10 * s), btn_y, btn_can_w, btn_h)
            if btn_can_rect.collidepoint((x, y)):
                self.state = self.prev_state_before_export
                return

            return

        # Ignore clicks in header or footer panel
        if y < self.header_height or y > self.height - self.footer_height:
            return

        if self.state == STATE_DRAW_POLYGON:
            if button == 1:  # Left-click: Add vertex
                if len(self.vertices) >= 2:
                    new_seg = (self.vertices[-1], (x, y))
                    for i in range(len(self.vertices) - 2):
                        prev_seg = (self.vertices[i], self.vertices[i + 1])
                        if segments_intersect(new_seg[0], new_seg[1], prev_seg[0], prev_seg[1]):
                            self.set_warning("New edge crosses an existing edge! Click elsewhere.")
                            return

                self.vertices.append((x, y))
                self.status_message = f"Added vertex {len(self.vertices)}. Right-click to close polygon."
            elif button == 3:  # Right-click: Close polygon
                self._close_polygon_and_triangulate()

        elif self.state == STATE_SELECT_START:
            if button == 1:
                if not is_point_in_polygon((x, y), self.ccw_poly):
                    self.set_warning("Start point (S) must be inside the polygon!")
                    return
                s_tri = find_triangle_containing_point((x, y), self.ccw_poly, self.triangles)
                if s_tri is None:
                    self.set_warning("Could not locate triangle for Start point. Click inside!")
                    return
                self.start_point = (x, y)
                self.start_tri = s_tri
                self.state = STATE_SELECT_TARGET
                self.status_message = "Start point S selected. Click inside polygon to place Target (T)."

        elif self.state == STATE_SELECT_TARGET:
            if button == 1:
                if not is_point_in_polygon((x, y), self.ccw_poly):
                    self.set_warning("Target point (T) must be inside the polygon!")
                    return
                t_tri = find_triangle_containing_point((x, y), self.ccw_poly, self.triangles)
                if t_tri is None:
                    self.set_warning("Could not locate triangle for Target point. Click inside!")
                    return
                self.target_point = (x, y)
                self.target_tri = t_tri

                # 1. Find corridor and portals
                self.corridor = find_triangle_corridor(self.triangles, self.start_tri, self.target_tri)
                self.portals = extract_portals(
                    self.ccw_poly, self.triangles, self.corridor, self.start_point, self.target_point
                )

                # 2. Extract Dual Tree and Corridor Path in Dual Tree
                self.centroids, self.dual_edges = get_dual_tree(self.ccw_poly, self.triangles)
                self.dual_path = get_dual_corridor_path(
                    self.corridor, self.centroids, self.start_point, self.target_point
                )

                # 3. Initialize Funnel Algorithm solver
                self.funnel_solver = FunnelAlgorithm(self.portals, ccw_poly=self.ccw_poly)

                # 4. First only show the polygon and the two points (S and T)
                self.state = STATE_SHOW_POLYGON
                self.status_message = (
                    "Polygon with Start (S) and Target (T). "
                    "Press ENTER to show Triangulation."
                )

                if self.record_mode and self.recorder:
                    self.recorder.reset_session()
                    self._capture_current_frame("00_polygon", "Step 0: Polygon & Points")

    def _capture_current_frame(self, step_tag: str, caption: str):
        """Renders canvas without HUD and records a step screenshot."""
        if not (self.record_mode and self.recorder):
            return
        self.screen.fill(COLOR_BG)
        self.draw_polygon_and_triangulation()
        self.draw_dual_tree()
        self.draw_portals()
        self.draw_funnel_state()
        self.draw_start_and_target()
        self.draw_apex()
        self.recorder.capture_step(
            self.screen, self.header_height, self.footer_height,
            step_tag, caption
        )

    def open_export_prompt(self):
        """Opens interactive modal to specify number of columns for grid plot."""
        if not self.recorder or not self.recorder.recorded_steps:
            self.set_warning("No steps recorded yet. Place S and T and step through to record steps.")
            return

        self.prev_state_before_export = self.state
        self.state = STATE_PROMPT_COLUMNS
        default_c = self.default_cols if self.default_cols is not None else 4
        self.columns_input_str = str(default_c)
        self.status_message = "Enter number of columns for grid plot (1 - 8), then press ENTER to export."

    def confirm_export_grid(self, custom_cols: Optional[int] = None) -> Optional[str]:
        """Generates grid plot using the user-specified column count."""
        if not self.recorder or not self.recorder.recorded_steps:
            self.state = self.prev_state_before_export
            return None

        if custom_cols is not None:
            ncols = custom_cols
        else:
            try:
                ncols = int(self.columns_input_str)
            except ValueError:
                ncols = self.default_cols if self.default_cols is not None else 4

        ncols = max(1, min(ncols, 8))
        self.default_cols = ncols

        title = "Funnel Algorithm"
        grid_file = self.recorder.build_grid_plot(title=title, ncols=ncols)
        self.state = self.prev_state_before_export
        self.status_message = f"Grid plot ({ncols} cols, {len(self.recorder.recorded_steps)} steps) saved: {grid_file}"
        return grid_file

    def handle_keydown(self, key: int):
        # Handle input when Column Prompt Modal is open
        if self.state == STATE_PROMPT_COLUMNS:
            if key == pygame.K_ESCAPE:
                self.state = self.prev_state_before_export
                self.status_message = "Grid export canceled."
                return
            elif key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.confirm_export_grid()
                return
            elif key in (pygame.K_BACKSPACE, pygame.K_DELETE):
                self.columns_input_str = self.columns_input_str[:-1]
                return
            elif key in (
                pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4, pygame.K_5, pygame.K_6, pygame.K_7, pygame.K_8,
                pygame.K_KP1, pygame.K_KP2, pygame.K_KP3, pygame.K_KP4, pygame.K_KP5, pygame.K_KP6, pygame.K_KP7, pygame.K_KP8
            ):
                digit_char = pygame.key.name(key)[-1]
                self.columns_input_str = digit_char
                return
            elif key in (pygame.K_UP, pygame.K_RIGHT, pygame.K_PLUS, pygame.K_EQUALS):
                try:
                    val = int(self.columns_input_str)
                except ValueError:
                    val = 4
                self.columns_input_str = str(min(8, val + 1))
                return
            elif key in (pygame.K_DOWN, pygame.K_LEFT, pygame.K_MINUS, pygame.K_UNDERSCORE):
                try:
                    val = int(self.columns_input_str)
                except ValueError:
                    val = 4
                self.columns_input_str = str(max(1, val - 1))
                return
            return

        # Global Hotkeys
        if key == pygame.K_ESCAPE:
            pygame.quit()
            sys.exit()

        elif key in (pygame.K_f, pygame.K_F11):
            self.toggle_fullscreen()

        elif key in (pygame.K_PLUS, pygame.K_EQUALS):
            # Increase resolution to next preset
            for w, h in RESOLUTION_PRESETS:
                if w > self.width:
                    self.set_resolution(w, h)
                    break

        elif key in (pygame.K_MINUS, pygame.K_UNDERSCORE):
            # Decrease resolution to previous preset
            for w, h in reversed(RESOLUTION_PRESETS):
                if w < self.width:
                    self.set_resolution(w, h)
                    break

        elif key == pygame.K_r:
            self.reset()

        elif key in (pygame.K_e, pygame.K_p):
            self.open_export_prompt()

        elif key == pygame.K_s:
            self.record_mode = not self.record_mode
            status_txt = "ON" if self.record_mode else "OFF"
            self.status_message = f"Step screenshot recording is now {status_txt}. (Press 'E' to export recorded steps to grid)."

        elif key in (pygame.K_u, pygame.K_BACKSPACE, pygame.K_LEFT):
            if self.state == STATE_DRAW_POLYGON and self.vertices:
                self.vertices.pop()
                self.status_message = f"Removed last vertex. {len(self.vertices)} vertices remaining."
            elif self.state == STATE_SHOW_POLYGON:
                self.target_point = None
                self.target_tri = None
                self.corridor.clear()
                self.portals.clear()
                self.centroids.clear()
                self.dual_edges.clear()
                self.dual_path.clear()
                self.funnel_solver = None
                if self.record_mode and self.recorder:
                    self.recorder.pop_last_step()
                self.state = STATE_SELECT_TARGET
                self.status_message = "Start point S selected. Click inside polygon to place Target (T)."
            elif self.state == STATE_SHOW_TRIANGULATION:
                if self.record_mode and self.recorder:
                    self.recorder.pop_last_step()
                self.state = STATE_SHOW_POLYGON
                self.status_message = "Polygon with Start (S) and Target (T). Press ENTER to show Triangulation."
            elif self.state == STATE_SHOW_DUAL_TREE:
                if self.record_mode and self.recorder:
                    self.recorder.pop_last_step()
                self.state = STATE_SHOW_TRIANGULATION
                self.status_message = "Triangulation displayed. Press ENTER to show Dual Tree."
            elif self.state == STATE_SHOW_PORTALS:
                if self.record_mode and self.recorder:
                    self.recorder.pop_last_step()
                self.state = STATE_SHOW_DUAL_TREE
                self.status_message = "Dual Tree displayed. Press ENTER to highlight Portals."
            elif self.state in (STATE_STEPPING, STATE_FINISHED) and self.funnel_solver:
                if self.funnel_solver.current_step_index == 0:
                    if self.record_mode and self.recorder:
                        self.recorder.pop_last_step()
                    self.state = STATE_SHOW_PORTALS
                    self.status_message = "Portals highlighted. Press ENTER to highlight Apex and Funnel."
                else:
                    self.funnel_solver.step_backward()
                    if self.record_mode and self.recorder:
                        self.recorder.pop_last_step()
                    self.state = STATE_STEPPING
                    curr = self.funnel_solver.current_state
                    self.status_message = f"[Step {curr.step_number}/{curr.total_steps - 1}] {curr.description}"

        elif key in (pygame.K_RETURN, pygame.K_SPACE):
            if self.state == STATE_SHOW_POLYGON:
                self.state = STATE_SHOW_TRIANGULATION
                self.status_message = (
                    f"Polygon triangulated ({len(self.triangles)} triangles). "
                    f"Press ENTER to show Dual Tree."
                )
                self._capture_current_frame("01_triangulation", "Step 1: Triangulation")

            elif self.state == STATE_SHOW_TRIANGULATION:
                self.state = STATE_SHOW_DUAL_TREE
                self.status_message = (
                    f"Dual Tree displayed ({len(self.centroids)} nodes, {len(self.corridor)} in corridor). "
                    f"Press ENTER to highlight Portals."
                )
                self._capture_current_frame("02_dual_tree", "Step 2: Dual Tree")

            elif self.state == STATE_SHOW_DUAL_TREE:
                self.state = STATE_SHOW_PORTALS
                self.status_message = (
                    "Corridor Portals highlighted. "
                    "Press ENTER to highlight Apex and Funnel lines."
                )
                self._capture_current_frame("03_portals", "Step 3: Highlighted Portals")

            elif self.state == STATE_SHOW_PORTALS and self.funnel_solver:
                self.state = STATE_STEPPING
                self.funnel_solver.reset_to_start()
                curr = self.funnel_solver.current_state
                self.status_message = (
                    f"[Step 0/{curr.total_steps - 1}] {curr.description} "
                    f"(Press ENTER to continue)"
                )
                self._capture_current_frame("04_funnel_init", "Step 4: Apex & Initial Funnel")

            elif self.state == STATE_STEPPING and self.funnel_solver:
                if not self.funnel_solver.is_finished:
                    new_st = self.funnel_solver.step_forward()
                    if self.funnel_solver.is_finished:
                        self.state = STATE_FINISHED
                        self.status_message = (
                            f"[Complete] {new_st.description} | Press 'E' to export grid plot or 'R' to reset."
                        )
                    else:
                        self.status_message = (
                            f"[Step {new_st.step_number}/{new_st.total_steps - 1}] {new_st.description} "
                            f"(Press ENTER to continue)"
                        )

                    if self.record_mode and self.recorder:
                        cap_num = len(self.recorder.recorded_steps)
                        if self.funnel_solver.is_finished:
                            self._capture_current_frame(
                                f"{cap_num:02d}_complete", f"Step {cap_num}: Shortest Path"
                            )
                            self.open_export_prompt()
                        elif new_st.is_crossing_step:
                            self._capture_current_frame(
                                f"{cap_num:02d}_crossing", f"Step {cap_num}: Funnel Crosses"
                            )
                        elif new_st.is_apex_move:
                            self._capture_current_frame(
                                f"{cap_num:02d}_apex_move", f"Step {cap_num}: Apex Moved"
                            )
                        elif new_st.dotted_left or new_st.dotted_right:
                            self._capture_current_frame(
                                f"{cap_num:02d}_widens", f"Step {cap_num}: Portal {new_st.portal_idx} (Widens)"
                            )
                        else:
                            self._capture_current_frame(
                                f"{cap_num:02d}_step", f"Step {cap_num}: Portal {new_st.portal_idx}"
                            )
                else:
                    self.state = STATE_FINISHED

            elif self.state == STATE_FINISHED and self.funnel_solver:
                self.status_message = (
                    "[Complete] Shortest path found. "
                    "Press 'E' to export grid plot or 'R' to draw a new polygon."
                )

    # --- RENDER METHODS ---

    def draw_polygon_and_triangulation(self):
        # 1. Draw crisp polygon fill and corridor fill directly onto white canvas
        if len(self.ccw_poly) >= 3 and self.state != STATE_DRAW_POLYGON:
            int_pts = [(int(round(p[0])), int(round(p[1]))) for p in self.ccw_poly]
            pygame.gfxdraw.filled_polygon(self.screen, int_pts, COLOR_POLY_FILL)
            pygame.gfxdraw.aapolygon(self.screen, int_pts, COLOR_POLY_FILL)

            # Highlight corridor triangles only when showing portals or stepping funnel
            if self.state in (STATE_SHOW_PORTALS, STATE_STEPPING) and self.corridor and self.triangles:
                for tri_idx in self.corridor:
                    tri = self.triangles[tri_idx]
                    t_pts = [
                        (int(round(self.ccw_poly[tri[0]][0])), int(round(self.ccw_poly[tri[0]][1]))),
                        (int(round(self.ccw_poly[tri[1]][0])), int(round(self.ccw_poly[tri[1]][1]))),
                        (int(round(self.ccw_poly[tri[2]][0])), int(round(self.ccw_poly[tri[2]][1]))),
                    ]
                    pygame.gfxdraw.filled_polygon(self.screen, t_pts, COLOR_CORRIDOR_FILL)
                    pygame.gfxdraw.aapolygon(self.screen, t_pts, COLOR_CORRIDOR_FILL)

        # 2. Highlight Portals with yellow UNDER the black dotted chords
        if self.portals and self.state in (STATE_SHOW_PORTALS, STATE_STEPPING):
            active_idx = (
                self.funnel_solver.current_state.portal_idx
                if (self.funnel_solver and self.state == STATE_STEPPING)
                else -1
            )
            for i, (l_pt, r_pt) in enumerate(self.portals):
                if dist_sq(l_pt, r_pt) <= EPSILON:
                    continue
                is_active = (self.state == STATE_SHOW_PORTALS) or (i == active_idx)
                color = COLOR_ACTIVE_PORTAL if is_active else COLOR_PORTAL_HIGHLIGHT
                width = (6.5 if is_active else 4.5) * self.scale
                draw_aa_line(self.screen, color, l_pt, r_pt, width=width)

        # 3. Draw ALL chords as black dotted lines (over yellow portal highlights)
        if (
            self.diagonals
            and self.state in (STATE_SHOW_TRIANGULATION, STATE_SHOW_DUAL_TREE, STATE_SHOW_PORTALS, STATE_STEPPING)
        ):
            diag_w = 1.5 * self.scale if self.state == STATE_SHOW_TRIANGULATION else 1.3 * self.scale
            for d in self.diagonals:
                draw_dashed_aa_line(
                    self.screen, COLOR_TRI_DIAG, d[0], d[1],
                    width=diag_w, dash_length=2.5 * self.scale, space_length=4.5 * self.scale
                )

        # 4. Draw polygon boundary edges
        active_poly = self.ccw_poly if len(self.ccw_poly) >= 3 else self.vertices
        n = len(active_poly)
        if n >= 2:
            for i in range(n - 1):
                draw_aa_line(self.screen, COLOR_POLY_EDGE, active_poly[i], active_poly[i + 1], width=2.0 * self.scale)

            if self.state != STATE_DRAW_POLYGON and n >= 3:
                draw_aa_line(self.screen, COLOR_POLY_EDGE, active_poly[-1], active_poly[0], width=2.0 * self.scale)

        # Draw rubber-band line while drawing
        if self.state == STATE_DRAW_POLYGON and n >= 1:
            mouse_pos = pygame.mouse.get_pos()
            draw_dashed_aa_line(
                self.screen, COLOR_RUBBER_BAND, active_poly[-1], mouse_pos,
                width=1.5, dash_length=5.0 * self.scale, space_length=3.0 * self.scale
            )

        # 5. Draw vertices
        v_radius = 4.5 * self.scale
        for pt in active_poly:
            draw_aa_circle(self.screen, COLOR_VERTEX, pt, v_radius)

    def draw_dual_tree(self):
        """Draws the dual tree in green: solid green for the corridor path, dotted green for all other edges."""
        if not self.centroids or self.state != STATE_SHOW_DUAL_TREE:
            return

        # Identify edges belonging to the shortest path in the dual tree
        path_edges = set()
        for k in range(len(self.dual_path) - 1):
            path_edges.add((self.dual_path[k], self.dual_path[k + 1]))
            path_edges.add((self.dual_path[k + 1], self.dual_path[k]))

        # 1. Draw non-corridor dual tree edges as dotted green lines
        for c1, c2 in self.dual_edges:
            if (c1, c2) not in path_edges:
                draw_dashed_aa_line(
                    self.screen, COLOR_DUAL_EDGE, c1, c2,
                    width=1.8 * self.scale, dash_length=2.5 * self.scale, space_length=4.5 * self.scale
                )

        # 2. Draw all centroid nodes (green)
        c_radius = 5.0 * self.scale
        for i, c in enumerate(self.centroids):
            in_corridor = (i in self.corridor)
            node_col = COLOR_DUAL_PATH if in_corridor else COLOR_DUAL_NODE
            draw_aa_circle(self.screen, node_col, c, c_radius)

        # 3. Draw the shortest path on the dual tree as a full solid green line
        if len(self.dual_path) >= 2:
            draw_aa_polyline(self.screen, COLOR_DUAL_PATH, self.dual_path, width=2.8 * self.scale)
            for p in self.dual_path:
                draw_aa_circle(self.screen, COLOR_DUAL_PATH, p, 4.0 * self.scale)

    def draw_portals(self):
        """Portals are drawn inside draw_polygon_and_triangulation beneath chords."""
        return

    def draw_funnel_state(self):
        """Draws the SSFA funnel, widening dotted boundary edges, crossing rays, yellow apex, and shortest path."""
        if not self.funnel_solver or self.state not in (STATE_STEPPING, STATE_FINISHED):
            return

        curr: FunnelState = self.funnel_solver.current_state

        # Last frame: ONLY show the polygon with the shortest path in BLACK
        if self.state == STATE_FINISHED:
            if len(curr.path_so_far) >= 2:
                draw_aa_polyline(self.screen, COLOR_PATH_FINAL, curr.path_so_far, width=3.4 * self.scale)
                for p in curr.path_so_far[1:-1]:
                    draw_aa_circle(self.screen, COLOR_PATH_FINAL, p, 4.5 * self.scale)
            return

        # 1. Widening & Crossing markers:
        #    - Crossing case: dotted ray from apex crossing opposite funnel edge
        #    - Widening case: only highlight the widened blue/red vertex (no dotted line)
        if curr.is_crossing_step and curr.crossing_line:
            cand_color = COLOR_LEFT_FUNNEL if curr.crossing_side == "left" else COLOR_RIGHT_FUNNEL
            draw_dashed_aa_line(
                self.screen, cand_color,
                curr.crossing_line[0], curr.crossing_line[1],
                width=2.4 * self.scale,
                dash_length=3.5 * self.scale,
                space_length=4.5 * self.scale
            )
            draw_aa_circle(self.screen, cand_color, curr.crossing_line[1], 4.5 * self.scale)
        else:
            if curr.dotted_left is not None:
                draw_aa_circle(self.screen, COLOR_LEFT_FUNNEL, curr.dotted_left, 5.5 * self.scale)

            if curr.dotted_right is not None:
                draw_aa_circle(self.screen, COLOR_RIGHT_FUNNEL, curr.dotted_right, 5.5 * self.scale)

        # 2. Single Blue Left Funnel Line & Single Red Right Funnel Line
        #    On crossing steps, remove the originally drawn funnel edge on the crossing side.
        line_w = 3.8 * self.scale
        draw_left = not (curr.is_crossing_step and curr.crossing_side == "left")
        draw_right = not (curr.is_crossing_step and curr.crossing_side == "right")

        if draw_left and dist_sq(curr.apex, curr.portal_left) > EPSILON:
            draw_aa_line(self.screen, COLOR_LEFT_FUNNEL, curr.apex, curr.portal_left, width=line_w)
            draw_aa_circle(self.screen, COLOR_LEFT_FUNNEL, curr.portal_left, 5.0 * self.scale)

        if draw_right and dist_sq(curr.apex, curr.portal_right) > EPSILON:
            draw_aa_line(self.screen, COLOR_RIGHT_FUNNEL, curr.apex, curr.portal_right, width=line_w)
            draw_aa_circle(self.screen, COLOR_RIGHT_FUNNEL, curr.portal_right, 5.0 * self.scale)

        # 3. Always indicate current gate endpoints (Left=Blue, Right=Red) for intermediate gates
        if curr.portal and 1 <= curr.portal_idx < len(self.portals) - 1:
            gate_l, gate_r = curr.portal
            draw_aa_circle(self.screen, COLOR_LEFT_FUNNEL, gate_l, 5.5 * self.scale)
            draw_aa_circle(self.screen, COLOR_RIGHT_FUNNEL, gate_r, 5.5 * self.scale)

        # 4. Confirmed Shortest Path so far while running (BLACK)
        if len(curr.path_so_far) >= 2:
            draw_aa_polyline(self.screen, COLOR_PATH, curr.path_so_far, width=3.0 * self.scale)
            for p in curr.path_so_far:
                draw_aa_circle(self.screen, COLOR_PATH, p, 3.8 * self.scale)

    def draw_start_and_target(self):
        marker_r = 9.0 * self.scale

        if self.start_point:
            sp = (int(self.start_point[0]), int(self.start_point[1]))
            draw_aa_circle(self.screen, COLOR_START, self.start_point, marker_r)
            lbl = self.font_bold.render("S", True, (255, 255, 255))
            self.screen.blit(lbl, (sp[0] - lbl.get_width() // 2, sp[1] - lbl.get_height() // 2))

        if self.target_point:
            tp = (int(self.target_point[0]), int(self.target_point[1]))
            draw_aa_circle(self.screen, COLOR_TARGET, self.target_point, marker_r)
            lbl = self.font_bold.render("T", True, (255, 255, 255))
            self.screen.blit(lbl, (tp[0] - lbl.get_width() // 2, tp[1] - lbl.get_height() // 2))

    def draw_apex(self):
        """Draws the yellow Apex dot above Start/corners during funnel stepping (no text label in image)."""
        if not self.funnel_solver or self.state != STATE_STEPPING:
            return
        curr: FunnelState = self.funnel_solver.current_state
        apex_r = 7.0 * self.scale
        draw_aa_circle(self.screen, COLOR_APEX_BORDER, curr.apex, apex_r + 1.8 * self.scale)
        draw_aa_circle(self.screen, COLOR_APEX, curr.apex, apex_r)

    def draw_hud(self):
        # Top Header Bar
        pygame.draw.rect(self.screen, COLOR_PANEL_BG, (0, 0, self.width, self.header_height))
        pygame.draw.line(self.screen, COLOR_PANEL_BORDER, (0, self.header_height), (self.width, self.header_height), 1)

        title = self.font_title.render("Funnel Algorithm", True, COLOR_TEXT_PRIMARY)
        self.screen.blit(title, (int(20 * self.scale), int(10 * self.scale)))

        # Phase indicator badge
        phase_text = {
            STATE_DRAW_POLYGON: "1. DRAW POLYGON",
            STATE_SELECT_START: "2. PLACE START (S)",
            STATE_SELECT_TARGET: "2. PLACE TARGET (T)",
            STATE_SHOW_POLYGON: "3. POLYGON & POINTS",
            STATE_SHOW_TRIANGULATION: "4. TRIANGULATION",
            STATE_SHOW_DUAL_TREE: "5. DUAL TREE",
            STATE_SHOW_PORTALS: "6. PORTALS",
            STATE_STEPPING: "7. FUNNEL STEPPING",
            STATE_FINISHED: "8. SHORTEST PATH",
        }.get(self.state, "")
        badge_color = COLOR_DUAL_PATH if self.state == STATE_SHOW_DUAL_TREE else COLOR_TEXT_ACCENT
        phase_surf = self.font_bold.render(phase_text, True, badge_color)
        self.screen.blit(phase_surf, (int(20 * self.scale), int(38 * self.scale)))

        # Live Recording Mode indicator
        if self.record_mode:
            rec_badge = self.font_bold.render("● REC", True, (220, 38, 38))
            self.screen.blit(rec_badge, (int(225 * self.scale), int(38 * self.scale)))

        # Legend on top right
        if self.state == STATE_SHOW_DUAL_TREE:
            legend_items = [
                ("Dual Node", COLOR_DUAL_NODE),
                ("Tree Edge (Dotted)", COLOR_DUAL_EDGE),
                ("Tree Path (Solid)", COLOR_DUAL_PATH),
            ]
            lx = self.width - int(510 * self.scale)
            for name, col in legend_items:
                draw_aa_circle(self.screen, col, (lx, int(32 * self.scale)), 5.0 * self.scale)
                txt = self.font_small.render(name, True, COLOR_TEXT_SECONDARY)
                self.screen.blit(txt, (lx + int(12 * self.scale), int(24 * self.scale)))
                lx += int(162 * self.scale)
        elif self.state == STATE_SHOW_PORTALS:
            legend_items = [
                ("Chords (Dotted)", COLOR_TRI_DIAG),
                ("Portal (Yellow)", COLOR_ACTIVE_PORTAL),
            ]
            lx = self.width - int(320 * self.scale)
            for name, col in legend_items:
                draw_aa_circle(self.screen, col, (lx, int(32 * self.scale)), 5.0 * self.scale)
                txt = self.font_small.render(name, True, COLOR_TEXT_SECONDARY)
                self.screen.blit(txt, (lx + int(12 * self.scale), int(24 * self.scale)))
                lx += int(150 * self.scale)
        elif self.state == STATE_STEPPING:
            legend_items = [
                ("Apex", COLOR_APEX),
                ("Left Funnel", COLOR_LEFT_FUNNEL),
                ("Right Funnel", COLOR_RIGHT_FUNNEL),
                ("Portal", COLOR_ACTIVE_PORTAL),
                ("Shortest Path", COLOR_PATH),
            ]
            lx = self.width - int(560 * self.scale)
            for name, col in legend_items:
                if col == COLOR_APEX:
                    draw_aa_circle(self.screen, COLOR_APEX_BORDER, (lx, int(32 * self.scale)), 6.0 * self.scale)
                draw_aa_circle(self.screen, col, (lx, int(32 * self.scale)), 5.0 * self.scale)
                txt = self.font_small.render(name, True, COLOR_TEXT_SECONDARY)
                self.screen.blit(txt, (lx + int(10 * self.scale), int(24 * self.scale)))
                lx += int(112 * self.scale)
        elif self.state == STATE_FINISHED:
            legend_items = [
                ("Start (S)", COLOR_START),
                ("Target (T)", COLOR_TARGET),
                ("Shortest Path", COLOR_PATH_FINAL),
            ]
            lx = self.width - int(360 * self.scale)
            for name, col in legend_items:
                draw_aa_circle(self.screen, col, (lx, int(32 * self.scale)), 5.0 * self.scale)
                txt = self.font_small.render(name, True, COLOR_TEXT_SECONDARY)
                self.screen.blit(txt, (lx + int(10 * self.scale), int(24 * self.scale)))
                lx += int(115 * self.scale)

        # Bottom Panel Bar
        panel_y = self.height - self.footer_height
        pygame.draw.rect(self.screen, COLOR_PANEL_BG, (0, panel_y, self.width, self.footer_height))
        pygame.draw.line(self.screen, COLOR_PANEL_BORDER, (0, panel_y), (self.width, panel_y), 1)

        # Status text (normal text below, not exaggerated)
        now = pygame.time.get_ticks()
        if self.warning_message and now < self.warning_timer:
            msg_surf = self.font_normal.render(f"Note: {self.warning_message}", True, COLOR_TEXT_WARN)
        else:
            msg_surf = self.font_normal.render(self.status_message, True, COLOR_TEXT_PRIMARY)
        self.screen.blit(msg_surf, (int(20 * self.scale), panel_y + int(12 * self.scale)))

        # Instructions / Controls Hint (including resolution, export, and recording shortcuts)
        res_info = f"{self.width}x{self.height}"
        rec_status = "ON" if self.record_mode else "OFF"
        controls = (
            f"[ENTER]: Next | [←/Backspace]: Back | [E/P]: Export Grid Plot | "
            f"[S]: Rec ({rec_status}) | [R]: Reset | [F]: Fullscreen | [+/-]: Res ({res_info})"
        )
        ctrl_surf = self.font_small.render(controls, True, COLOR_TEXT_SECONDARY)
        self.screen.blit(ctrl_surf, (int(20 * self.scale), panel_y + int(44 * self.scale)))

    def draw_column_prompt_modal(self):
        """Renders an interactive modal dialog to select the number of columns (1 - 8) for grid plot."""
        # 1. Dim background
        overlay = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        overlay.fill((15, 23, 42, 130))  # Semi-transparent dark slate overlay
        self.screen.blit(overlay, (0, 0))

        cx = self.width // 2
        cy = self.height // 2
        s = self.scale

        mw = int(460 * s)
        mh = int(240 * s)
        modal_rect = pygame.Rect(cx - mw // 2, cy - mh // 2, mw, mh)

        # Modal shadow & background
        shadow_rect = modal_rect.inflate(int(8 * s), int(8 * s))
        pygame.draw.rect(self.screen, (0, 0, 0, 35), shadow_rect, border_radius=int(14 * s))
        pygame.draw.rect(self.screen, COLOR_BG, modal_rect, border_radius=int(12 * s))
        pygame.draw.rect(self.screen, COLOR_PANEL_BORDER, modal_rect, width=int(1.5 * s), border_radius=int(12 * s))

        # Header Title
        title_surf = self.font_title.render("Export Grid Plot", True, COLOR_TEXT_PRIMARY)
        self.screen.blit(title_surf, (cx - title_surf.get_width() // 2, modal_rect.y + int(20 * s)))

        # Subtitle
        n_steps = len(self.recorder.recorded_steps) if self.recorder else 0
        sub_text = f"Recorded {n_steps} steps. Select number of columns in plot (1 – 8):"
        sub_surf = self.font_small.render(sub_text, True, COLOR_TEXT_SECONDARY)
        self.screen.blit(sub_surf, (cx - sub_surf.get_width() // 2, modal_rect.y + int(56 * s)))

        # Selected column value
        try:
            curr_cols = int(self.columns_input_str)
        except ValueError:
            curr_cols = self.default_cols if self.default_cols else 4

        # Render 8 Column Selection Pills: [1] [2] [3] [4] [5] [6] [7] [8]
        pill_w = int(38 * s)
        pill_h = int(38 * s)
        gap = int(10 * s)
        total_pills_w = 8 * pill_w + 7 * gap
        pills_x0 = cx - total_pills_w // 2
        pills_y = modal_rect.y + int(92 * s)

        for i in range(1, 9):
            px = pills_x0 + (i - 1) * (pill_w + gap)
            p_rect = pygame.Rect(px, pills_y, pill_w, pill_h)
            is_active = (i == curr_cols)

            if is_active:
                pygame.draw.rect(self.screen, COLOR_TEXT_ACCENT, p_rect, border_radius=int(8 * s))
                txt_col = (255, 255, 255)
            else:
                pygame.draw.rect(self.screen, COLOR_PANEL_BG, p_rect, border_radius=int(8 * s))
                pygame.draw.rect(self.screen, COLOR_PANEL_BORDER, p_rect, width=int(1 * s), border_radius=int(8 * s))
                txt_col = COLOR_TEXT_PRIMARY

            lbl = self.font_bold.render(str(i), True, txt_col)
            self.screen.blit(lbl, (px + (pill_w - lbl.get_width()) // 2, pills_y + (pill_h - lbl.get_height()) // 2))

        # Bottom Buttons: [ Export Plot (ENTER) ]   [ Cancel (ESC) ]
        btn_y = modal_rect.y + int(165 * s)

        # Export Button
        btn_exp_w = int(210 * s)
        btn_h = int(40 * s)
        btn_exp_rect = pygame.Rect(cx - btn_exp_w - int(10 * s), btn_y, btn_exp_w, btn_h)
        pygame.draw.rect(self.screen, COLOR_TEXT_ACCENT, btn_exp_rect, border_radius=int(8 * s))
        exp_lbl = self.font_bold.render(f"Export ({curr_cols} cols) [ENTER]", True, (255, 255, 255))
        self.screen.blit(exp_lbl, (btn_exp_rect.x + (btn_exp_w - exp_lbl.get_width()) // 2, btn_y + (btn_h - exp_lbl.get_height()) // 2))

        # Cancel Button
        btn_can_w = int(120 * s)
        btn_can_rect = pygame.Rect(cx + int(10 * s), btn_y, btn_can_w, btn_h)
        pygame.draw.rect(self.screen, COLOR_PANEL_BG, btn_can_rect, border_radius=int(8 * s))
        pygame.draw.rect(self.screen, COLOR_PANEL_BORDER, btn_can_rect, width=int(1 * s), border_radius=int(8 * s))
        can_lbl = self.font_normal.render("Cancel [ESC]", True, COLOR_TEXT_SECONDARY)
        self.screen.blit(can_lbl, (btn_can_rect.x + (btn_can_w - can_lbl.get_width()) // 2, btn_y + (btn_h - can_lbl.get_height()) // 2))

    def run(self):
        """Main game/application loop."""
        running = True
        while running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False

                elif event.type == pygame.VIDEORESIZE and not self.fullscreen:
                    new_w = max(800, event.w)
                    new_h = max(600, event.h)
                    self.set_resolution(new_w, new_h)

                elif event.type == pygame.MOUSEBUTTONDOWN:
                    self.handle_mouse_click(event.pos, event.button)

                elif event.type == pygame.KEYDOWN:
                    self.handle_keydown(event.key)

            # Rendering (Crisp white theme)
            self.screen.fill(COLOR_BG)
            self.draw_polygon_and_triangulation()
            self.draw_dual_tree()
            self.draw_portals()
            self.draw_funnel_state()
            self.draw_start_and_target()
            self.draw_apex()
            self.draw_hud()

            if self.state == STATE_PROMPT_COLUMNS:
                self.draw_column_prompt_modal()

            pygame.display.flip()
            self.clock.tick(60)

        pygame.quit()


def parse_args():
    parser = argparse.ArgumentParser(description="Interactive Funnel Algorithm (High Resolution)")
    parser.add_argument(
        "--res", type=str, default="1920x1080",
        help="Resolution preset: 1080p (1920x1080), 1440p (2560x1440), 4k (3840x2160), 900p (1600x900), 720p (1280x720), max/native, or WxH"
    )
    parser.add_argument("--width", type=int, default=None, help="Window width in pixels")
    parser.add_argument("--height", type=int, default=None, help="Window height in pixels")
    parser.add_argument("--fullscreen", action="store_true", help="Start in native fullscreen mode")
    parser.add_argument(
        "--no-record", action="store_true",
        help="Disable automatic direct step screenshot recording (enabled by default)"
    )
    parser.add_argument(
        "--screenshots", "--record", dest="record_folder", type=str, default=None,
        help="Custom output folder path for direct step screenshots and grid plot"
    )
    parser.add_argument(
        "--cols", "--columns", type=int, default=None,
        help="Default number of columns for grid plot (1-8)"
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()

    # Resolution aliases
    aliases = {
        "1080p": (1920, 1080),
        "1080": (1920, 1080),
        "fhd": (1920, 1080),
        "1440p": (2560, 1440),
        "1440": (2560, 1440),
        "2k": (2560, 1440),
        "qhd": (2560, 1440),
        "4k": (3840, 2160),
        "2160p": (3840, 2160),
        "uhd": (3840, 2160),
        "900p": (1600, 900),
        "720p": (1280, 720),
        "hd": (1280, 720),
    }

    width, height = 1920, 1080

    if args.res:
        res_lower = args.res.strip().lower()
        if res_lower in aliases:
            width, height = aliases[res_lower]
        elif res_lower in ("max", "native", "desktop"):
            pygame.init()
            try:
                desktop_sizes = pygame.display.get_desktop_sizes()
                if desktop_sizes:
                    width, height = desktop_sizes[0]
            except Exception:
                pass
        elif "x" in res_lower:
            parts = res_lower.split("x")
            try:
                width, height = int(parts[0]), int(parts[1])
            except ValueError:
                pass

    if args.width:
        width = args.width
    if args.height:
        height = args.height

    record_mode = not args.no_record
    rec_folder = args.record_folder if (args.record_folder and len(args.record_folder) > 0) else None

    app = FunnelInteractiveApp(
        width=width, height=height, fullscreen=args.fullscreen,
        record_mode=record_mode, screenshot_folder=rec_folder,
        default_cols=args.cols
    )

    app.run()
