"""
Alternative Matplotlib-based Interactive Funnel Algorithm Runner.
Supports drawing polygon with mouse clicks (left click add vertex, right click close),
automatic triangulation, clicking twice for S and T, viewing the dual tree,
and stepping through the Funnel Algorithm with boundary crossing visualization.
"""

from __future__ import annotations
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon as MplPolygon
from typing import List, Tuple, Optional
from geometry import (
    Point, is_simple_polygon, is_point_in_polygon,
    triangulate_ear_clipping, find_triangle_containing_point,
    find_triangle_corridor, extract_portals, dist, dist_sq, EPSILON,
    get_dual_tree, get_dual_corridor_path
)
from funnel import FunnelAlgorithm


class MatplotlibFunnelApp:

    def __init__(self):
        plt.rcParams['figure.dpi'] = 200
        plt.rcParams['lines.antialiased'] = True
        plt.rcParams['patch.antialiased'] = True
        plt.rcParams['text.antialiased'] = True
        self.fig, self.ax = plt.subplots(figsize=(14, 9), dpi=200)
        self.fig.canvas.manager.set_window_title("Funnel Algorithm (Matplotlib Interactive)")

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

        # Dual Tree
        self.centroids: List[Point] = []
        self.dual_edges: List[Tuple[Point, Point]] = []
        self.dual_path: List[Point] = []

        self.funnel_solver: Optional[FunnelAlgorithm] = None
        self.state = "DRAW"  # DRAW, SELECT_S, SELECT_T, DUAL_TREE, STEPPING, DONE
        self.status_text = "Phase 1: Left-click to add polygon vertices. Right-click to close polygon."

        self.cid_click = self.fig.canvas.mpl_connect('button_press_event', self.on_click)
        self.cid_key = self.fig.canvas.mpl_connect('key_press_event', self.on_key)

        self._init_plot()

    def _init_plot(self):
        self.ax.clear()
        self.ax.set_xlim(0, 100)
        self.ax.set_ylim(0, 100)
        self.ax.set_aspect('equal')
        self.ax.grid(True, linestyle=':', alpha=0.5)
        self.ax.set_title(self.status_text, fontsize=11, fontweight='bold', pad=12)
        self.fig.tight_layout()

    def update_display(self):
        self.ax.clear()
        self.ax.set_aspect('equal')
        self.ax.grid(True, linestyle=':', alpha=0.4)

        # Autoscale bounds
        all_pts = list(self.vertices)
        if self.start_point:
            all_pts.append(self.start_point)
        if self.target_point:
            all_pts.append(self.target_point)

        if all_pts:
            xs = [p[0] for p in all_pts]
            ys = [p[1] for p in all_pts]
            dx = max(max(xs) - min(xs), 10)
            dy = max(max(ys) - min(ys), 10)
            margin = max(dx, dy) * 0.15
            self.ax.set_xlim(min(xs) - margin, max(xs) + margin)
            self.ax.set_ylim(min(ys) - margin, max(ys) + margin)
        else:
            self.ax.set_xlim(0, 100)
            self.ax.set_ylim(0, 100)

        # 1. Draw corridor triangles (only in PORTALS and STEPPING phases)
        if self.state in ("PORTALS", "STEPPING") and self.corridor and self.triangles and self.ccw_poly:
            for t_idx in self.corridor:
                tri = self.triangles[t_idx]
                pts = [self.ccw_poly[tri[0]], self.ccw_poly[tri[1]], self.ccw_poly[tri[2]]]
                patch = MplPolygon(pts, closed=True, facecolor='#e5ebf3', edgecolor='none', alpha=0.8)
                self.ax.add_patch(patch)

        # 2. Highlight Portals with yellow (behind black dotted chords)
        if self.state in ("PORTALS", "STEPPING") and self.portals:
            active_idx = self.funnel_solver.current_state.portal_idx if (self.funnel_solver and self.state == "STEPPING") else -1
            for i, (l_pt, r_pt) in enumerate(self.portals):
                if dist_sq(l_pt, r_pt) <= EPSILON:
                    continue
                is_active = (self.state == "PORTALS") or (i == active_idx)
                col = '#facc15' if is_active else '#fef08a'
                lw = 6.0 if is_active else 4.0
                self.ax.plot([l_pt[0], r_pt[0]], [l_pt[1], r_pt[1]], color=col, linewidth=lw, solid_capstyle='round')

        # 3. Draw all chords as black dotted lines (TRIANGULATION, DUAL_TREE, PORTALS, STEPPING)
        if self.state in ("TRIANGULATION", "DUAL_TREE", "PORTALS", "STEPPING") and self.diagonals:
            for d in self.diagonals:
                self.ax.plot([d[0][0], d[1][0]], [d[0][1], d[1][1]], color='#111827', linestyle=':', linewidth=1.2)

        # 4. Draw polygon edges & vertices
        active_poly = self.ccw_poly if len(self.ccw_poly) >= 3 else self.vertices
        if len(active_poly) >= 2:
            xs = [p[0] for p in active_poly]
            ys = [p[1] for p in active_poly]
            if self.state != "DRAW" and len(active_poly) >= 3:
                xs.append(active_poly[0][0])
                ys.append(active_poly[0][1])
            self.ax.plot(xs, ys, color='#475569', linewidth=2, marker='o', markersize=4)

        # 5. Draw Dual Tree in green (solid line on corridor path, dotted elsewhere)
        if self.state == "DUAL_TREE" and self.centroids:
            path_edges = set()
            for k in range(len(self.dual_path) - 1):
                path_edges.add((self.dual_path[k], self.dual_path[k + 1]))
                path_edges.add((self.dual_path[k + 1], self.dual_path[k]))
            for c1, c2 in self.dual_edges:
                if (c1, c2) not in path_edges:
                    self.ax.plot([c1[0], c2[0]], [c1[1], c2[1]], color='#4ade80', linestyle=':', linewidth=1.6)
            c_xs = [c[0] for c in self.centroids]
            c_ys = [c[1] for c in self.centroids]
            self.ax.plot(c_xs, c_ys, 'o', color='#22c55e', markersize=6, label="Dual Tree Nodes")

            if len(self.dual_path) >= 2:
                dp_xs = [p[0] for p in self.dual_path]
                dp_ys = [p[1] for p in self.dual_path]
                self.ax.plot(dp_xs, dp_ys, color='#15803d', linewidth=2.6, marker='s', markersize=6, label="Dual Corridor")

        # 6. Draw Funnel state (STEPPING) or final Shortest Path only in Black (DONE)
        if self.funnel_solver and self.state == "DONE":
            st = self.funnel_solver.current_state
            if len(st.path_so_far) >= 2:
                p_xs = [p[0] for p in st.path_so_far]
                p_ys = [p[1] for p in st.path_so_far]
                self.ax.plot(p_xs, p_ys, color='#111827', linewidth=3.0, marker='o', markersize=5, label="Shortest Path")

        elif self.funnel_solver and self.state == "STEPPING":
            st = self.funnel_solver.current_state

            # Crossing dotted ray from apex, or widening vertex only (no dotted line)
            if st.is_crossing_step and st.crossing_line:
                cl = st.crossing_line
                col = '#2563eb' if st.crossing_side == 'left' else '#dc2626'
                self.ax.plot([cl[0][0], cl[1][0]], [cl[0][1], cl[1][1]], color=col, linestyle=':', linewidth=2.2, marker='o', markersize=4)
            else:
                if st.dotted_left is not None:
                    self.ax.plot(st.dotted_left[0], st.dotted_left[1], marker='o', markersize=6, color='#2563eb', zorder=7)
                if st.dotted_right is not None:
                    self.ax.plot(st.dotted_right[0], st.dotted_right[1], marker='o', markersize=6, color='#dc2626', zorder=7)

            # Single solid Blue left funnel line & single solid Red right funnel line
            # On crossing steps, remove the originally drawn funnel edge on the crossing side
            draw_left = not (st.is_crossing_step and st.crossing_side == "left")
            draw_right = not (st.is_crossing_step and st.crossing_side == "right")
            if draw_left and dist_sq(st.apex, st.portal_left) > EPSILON:
                self.ax.plot(
                    [st.apex[0], st.portal_left[0]], [st.apex[1], st.portal_left[1]],
                    color='#2563eb', linewidth=3.2, marker='o', markersize=5, label="Left Funnel"
                )
            if draw_right and dist_sq(st.apex, st.portal_right) > EPSILON:
                self.ax.plot(
                    [st.apex[0], st.portal_right[0]], [st.apex[1], st.portal_right[1]],
                    color='#dc2626', linewidth=3.2, marker='o', markersize=5, label="Right Funnel"
                )

            # Always indicate current gate endpoints (Left=Blue, Right=Red) for intermediate gates
            if st.portal and 1 <= st.portal_idx < len(self.portals) - 1:
                gate_l, gate_r = st.portal
                self.ax.plot(gate_l[0], gate_l[1], marker='o', markersize=6, color='#2563eb', zorder=7)
                self.ax.plot(gate_r[0], gate_r[1], marker='o', markersize=6, color='#dc2626', zorder=7)

            # Confirmed Shortest path so far (black while running)
            if len(st.path_so_far) >= 2:
                p_xs = [p[0] for p in st.path_so_far]
                p_ys = [p[1] for p in st.path_so_far]
                self.ax.plot(p_xs, p_ys, color='#111827', linewidth=2.6, marker='o', markersize=4, label="Shortest Path")

        # 7. Draw S and T points (always grey)
        pt_col = '#6b7280'
        if self.start_point:
            self.ax.plot(self.start_point[0], self.start_point[1], 'o', color=pt_col, markersize=10, label="Start (S)", zorder=8)
            self.ax.text(self.start_point[0] + 0.5, self.start_point[1] + 0.5, "S", color=pt_col, fontweight='bold', zorder=8)
        if self.target_point:
            self.ax.plot(self.target_point[0], self.target_point[1], 'o', color=pt_col, markersize=10, label="Target (T)", zorder=8)
            self.ax.text(self.target_point[0] + 0.5, self.target_point[1] + 0.5, "T", color=pt_col, fontweight='bold', zorder=8)

        # 8. Draw Apex above Start vertex when stepping
        if self.funnel_solver and self.state == "STEPPING":
            st = self.funnel_solver.current_state
            self.ax.plot(st.apex[0], st.apex[1], marker='o', markersize=8, markerfacecolor='#facc15', markeredgecolor='#111827', markeredgewidth=1.4, label="Apex", zorder=10)

        self.ax.set_title(self.status_text, fontsize=10, pad=10)
        self.fig.canvas.draw_idle()

    def on_click(self, event):
        if event.xdata is None or event.ydata is None:
            return
        x, y = float(event.xdata), float(event.ydata)

        if self.state == "DRAW":
            if event.button == 1:  # Left click: vertex
                self.vertices.append((x, y))
                self.status_text = f"Added vertex {len(self.vertices)}. Right-click to close."
                self.update_display()
            elif event.button == 3:  # Right click: close
                if len(self.vertices) < 3:
                    self.status_text = "Need at least 3 vertices! Continue clicking."
                    self.update_display()
                    return
                valid, msg = is_simple_polygon(self.vertices)
                if not valid:
                    self.status_text = f"Invalid: {msg} Click to add or restart."
                    self.update_display()
                    return

                self.ccw_poly, self.triangles, self.diagonals = triangulate_ear_clipping(self.vertices)
                self.state = "SELECT_S"
                self.status_text = "Polygon closed. Click inside polygon to place Start point (S)."
                self.update_display()

        elif self.state == "SELECT_S":
            if event.button == 1:
                if not is_point_in_polygon((x, y), self.ccw_poly):
                    self.status_text = "Point is outside polygon. Click inside."
                    self.update_display()
                    return
                s_tri = find_triangle_containing_point((x, y), self.ccw_poly, self.triangles)
                self.start_point = (x, y)
                self.start_tri = s_tri
                self.state = "SELECT_T"
                self.status_text = "Start S placed. Click inside polygon to place Target point (T)."
                self.update_display()

        elif self.state == "SELECT_T":
            if event.button == 1:
                if not is_point_in_polygon((x, y), self.ccw_poly):
                    self.status_text = "Point is outside polygon. Click inside."
                    self.update_display()
                    return
                t_tri = find_triangle_containing_point((x, y), self.ccw_poly, self.triangles)
                self.target_point = (x, y)
                self.target_tri = t_tri

                self.corridor = find_triangle_corridor(self.triangles, self.start_tri, self.target_tri)
                self.portals = extract_portals(
                    self.ccw_poly, self.triangles, self.corridor, self.start_point, self.target_point
                )
                self.centroids, self.dual_edges = get_dual_tree(self.ccw_poly, self.triangles)
                self.dual_path = get_dual_corridor_path(
                    self.corridor, self.centroids, self.start_point, self.target_point
                )
                self.funnel_solver = FunnelAlgorithm(self.portals, ccw_poly=self.ccw_poly)

                self.state = "POLYGON"
                self.status_text = "Polygon with S and T. Press [ENTER] to show Triangulation."
                self.update_display()

    def on_key(self, event):
        if event.key in ('enter', ' '):
            if self.state == "POLYGON":
                self.state = "TRIANGULATION"
                self.status_text = "Triangulation displayed. Press [ENTER] to show Dual Tree."
                self.update_display()
            elif self.state == "TRIANGULATION":
                self.state = "DUAL_TREE"
                self.status_text = "Dual Tree displayed. Press [ENTER] to highlight Portals."
                self.update_display()
            elif self.state == "DUAL_TREE":
                self.state = "PORTALS"
                self.status_text = "Portals highlighted. Press [ENTER] to show Apex & initial Funnel."
                self.update_display()
            elif self.state == "PORTALS" and self.funnel_solver:
                self.state = "STEPPING"
                self.funnel_solver.reset_to_start()
                st = self.funnel_solver.current_state
                self.status_text = f"[Step 0/{st.total_steps - 1}] {st.description} (Press ENTER)"
                self.update_display()
            elif self.state == "STEPPING" and self.funnel_solver:
                if not self.funnel_solver.is_finished:
                    st = self.funnel_solver.step_forward()
                    if self.funnel_solver.is_finished:
                        self.state = "DONE"
                        self.status_text = f"[Complete] {st.description} (Press 'r' to reset)"
                    else:
                        self.status_text = f"[Step {st.step_number}/{st.total_steps - 1}] {st.description} (Press ENTER)"
                    self.update_display()

        elif event.key == 'r':
            self.vertices.clear()
            self.ccw_poly.clear()
            self.triangles.clear()
            self.diagonals.clear()
            self.start_point = None
            self.target_point = None
            self.corridor.clear()
            self.portals.clear()
            self.centroids.clear()
            self.dual_edges.clear()
            self.dual_path.clear()
            self.funnel_solver = None
            self.state = "DRAW"
            self.status_text = "Phase 1: Left-click to add polygon vertices. Right-click to close polygon."
            self._init_plot()


def main():
    app = MatplotlibFunnelApp()
    plt.show()


if __name__ == "__main__":
    main()
