"""
Step-by-step Simple Stupid Funnel Algorithm (SSFA) implementation following
Mikko Mononen's Digesting Duck formulation for finding Euclidean shortest paths
through a corridor of portals.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Tuple, Optional
from geometry import Point, cross2d, dist, dist_sq, EPSILON


def _peq(a: Point, b: Point) -> bool:
    """Checks point equality within geometric tolerance."""
    return dist_sq(a, b) <= EPSILON


@dataclass
class FunnelState:
    step_number: int
    total_steps: int
    apex: Point
    portal_left: Point
    portal_right: Point
    portal_idx: int = 0
    portal: Optional[Tuple[Point, Point]] = None
    path_so_far: List[Point] = field(default_factory=list)
    description: str = ""
    is_complete: bool = False
    path_length: float = 0.0

    # Dotted edges shown when a portal endpoint moves without updating the funnel (widens)
    dotted_left: Optional[Point] = None
    dotted_right: Optional[Point] = None
    dotted_left_path: List[Point] = field(default_factory=list)
    dotted_right_path: List[Point] = field(default_factory=list)

    # Crossing visualization (before apex advances to corner)
    is_crossing_step: bool = False
    is_apex_move: bool = False
    crossing_line: Optional[Tuple[Point, Point]] = None
    crossed_segment: Optional[Tuple[Point, Point]] = None
    crossing_point: Optional[Point] = None
    crossing_side: str = ""  # "left" or "right"

    @property
    def left_chain(self) -> List[Point]:
        if _peq(self.apex, self.portal_left):
            return [self.apex]
        return [self.apex, self.portal_left]

    @property
    def right_chain(self) -> List[Point]:
        if _peq(self.apex, self.portal_right):
            return [self.apex]
        return [self.apex, self.portal_right]


class FunnelAlgorithm:
    """
    Executes Mikko Mononen's Simple Stupid Funnel Algorithm (SSFA) step-by-step.
    Maintains a single left edge (apex -> portal_left) and a single right edge
    (apex -> portal_right), plus optional dotted lines along polygon edges when
    a portal endpoint widens, or crossing rays when the funnel crosses.
    """

    def __init__(self, portals: List[Tuple[Point, Point]], ccw_poly: Optional[List[Point]] = None):
        self.portals = portals
        self.ccw_poly = ccw_poly
        self.states: List[FunnelState] = []
        self._current_index = 0
        self._compute_all_steps()

    def _get_boundary_path(self, p_start: Point, p_end: Point, direction: int) -> List[Point]:
        """
        Traces polygon boundary edges from p_start to p_end.
        In ccw_poly (oriented by cross2d), Right boundary advances by +1 (CCW)
        and Left boundary advances by -1 (CW).
        """
        if _peq(p_start, p_end):
            return [p_start]
        if not self.ccw_poly or len(self.ccw_poly) < 3:
            return [p_start, p_end]

        n = len(self.ccw_poly)
        idx_start = min(range(n), key=lambda k: dist_sq(p_start, self.ccw_poly[k]))
        idx_end = min(range(n), key=lambda k: dist_sq(p_end, self.ccw_poly[k]))
        if dist_sq(p_start, self.ccw_poly[idx_start]) > 1e-4 or dist_sq(p_end, self.ccw_poly[idx_end]) > 1e-4:
            return [p_start, p_end]
        if idx_start == idx_end:
            return [p_start]

        path = [self.ccw_poly[idx_start]]
        curr = idx_start
        for _ in range(n):
            curr = (curr + direction) % n
            path.append(self.ccw_poly[curr])
            if curr == idx_end:
                break
        return path

    @property
    def current_state(self) -> FunnelState:
        if not self.states:
            raise ValueError("No states available in FunnelAlgorithm.")
        return self.states[self._current_index]

    @property
    def current_step_index(self) -> int:
        return self._current_index

    @property
    def total_steps(self) -> int:
        return len(self.states)

    @property
    def is_finished(self) -> bool:
        return self._current_index >= len(self.states) - 1

    def step_forward(self) -> FunnelState:
        """Advances one step if not already finished."""
        if self._current_index < len(self.states) - 1:
            self._current_index += 1
        return self.current_state

    def step_backward(self) -> FunnelState:
        """Steps backward one step if not at the beginning."""
        if self._current_index > 0:
            self._current_index -= 1
        return self.current_state

    def reset_to_start(self):
        self._current_index = 0

    def _calculate_path_length(self, path: List[Point]) -> float:
        total = 0.0
        for i in range(len(path) - 1):
            total += dist(path[i], path[i + 1])
        return total

    def _compute_all_steps(self):
        """Precomputes all SSFA steps for interactive forward/backward navigation."""
        if len(self.portals) < 2:
            s = self.portals[0][0] if self.portals else (0.0, 0.0)
            self.states.append(
                FunnelState(
                    step_number=0,
                    total_steps=1,
                    apex=s,
                    portal_left=s,
                    portal_right=s,
                    portal_idx=0,
                    portal=None,
                    path_so_far=[s],
                    description="Trivial path: Start and Target are identical.",
                    is_complete=True,
                    path_length=0.0,
                )
            )
            return

        s = self.portals[0][0]
        t = self.portals[-1][0]

        # Case 1: Start and Target are in the same triangle (portals = [(s,s), (t,t)])
        if len(self.portals) == 2:
            path = [s, t]
            length = self._calculate_path_length(path)
            self.states.append(
                FunnelState(
                    step_number=0,
                    total_steps=2,
                    apex=s,
                    portal_left=t,
                    portal_right=t,
                    portal_idx=1,
                    portal=(t, t),
                    path_so_far=[s],
                    description="Apex at S with direct line of sight to Target T.",
                    is_complete=False,
                    path_length=0.0,
                )
            )
            self.states.append(
                FunnelState(
                    step_number=1,
                    total_steps=2,
                    apex=t,
                    portal_left=t,
                    portal_right=t,
                    portal_idx=1,
                    portal=(t, t),
                    path_so_far=path,
                    description="Shortest path complete!",
                    is_complete=True,
                    path_length=length,
                )
            )
            return

        # General Case: At least one intermediate portal
        num_portals = len(self.portals)
        apex = s
        portal_left = self.portals[1][0]
        portal_right = self.portals[1][1]
        left_idx = 1
        right_idx = 1
        path = [apex]

        raw_states: List[FunnelState] = []

        # Initial funnel frame: Highlight apex at S and the two initial funnel lines to Portal 1
        raw_states.append(
            FunnelState(
                step_number=0,
                total_steps=0,
                apex=apex,
                portal_left=portal_left,
                portal_right=portal_right,
                portal_idx=1,
                portal=self.portals[1],
                path_so_far=list(path),
                description=(
                    f"Apex at S ({apex[0]:.1f}, {apex[1]:.1f}) with Left (blue) and Right (red) "
                    f"funnel lines to Portal 1."
                ),
                is_complete=False,
                path_length=0.0,
            )
        )

        def emit_reopen_after_apex_move(next_i: int, reason_corner: Point):
            """Re-opens the funnel at next_i after apex moves to reason_corner."""
            nonlocal portal_left, portal_right, left_idx, right_idx
            nl, nr = self.portals[next_i]
            portal_left = nl
            portal_right = nr
            left_idx = next_i
            right_idx = next_i
            raw_states.append(
                FunnelState(
                    step_number=len(raw_states),
                    total_steps=0,
                    apex=apex,
                    portal_left=portal_left,
                    portal_right=portal_right,
                    portal_idx=next_i,
                    portal=self.portals[next_i],
                    path_so_far=list(path),
                    description=(
                        f"Apex moved to ({reason_corner[0]:.1f}, {reason_corner[1]:.1f}). "
                        f"Funnel restarted from Portal {next_i}."
                    ),
                    is_complete=False,
                    path_length=self._calculate_path_length(path),
                    is_apex_move=True,
                )
            )

        i = 2
        while i < num_portals:
            new_l, new_r = self.portals[i]
            is_last = (i == num_portals - 1)

            if is_last:
                # Final portal (T, T): test against original portal_left and portal_right
                if not _peq(apex, portal_left) and cross2d(apex, portal_left, t) > EPSILON:
                    # Target crosses over Left funnel line -> apex moves to portal_left
                    corner = portal_left
                    raw_states.append(
                        FunnelState(
                            step_number=len(raw_states),
                            total_steps=0,
                            apex=apex,
                            portal_left=portal_left,
                            portal_right=portal_right,
                            portal_idx=i,
                            portal=self.portals[i],
                            path_so_far=list(path),
                            description=(
                                f"Target T crosses Left funnel line at ({corner[0]:.1f}, {corner[1]:.1f}). "
                                f"Apex moves next."
                            ),
                            is_complete=False,
                            path_length=self._calculate_path_length(path),
                            dotted_right=t,
                            is_crossing_step=True,
                            crossing_line=(apex, t),
                            crossed_segment=(apex, corner),
                            crossing_point=corner,
                            crossing_side="right",
                        )
                    )
                    apex = corner
                    if not _peq(path[-1], apex):
                        path.append(apex)
                    i = left_idx + 1
                    emit_reopen_after_apex_move(i, corner)
                    i += 1
                    continue

                elif not _peq(apex, portal_right) and cross2d(apex, portal_right, t) < -EPSILON:
                    # Target crosses over Right funnel line -> apex moves to portal_right
                    corner = portal_right
                    raw_states.append(
                        FunnelState(
                            step_number=len(raw_states),
                            total_steps=0,
                            apex=apex,
                            portal_left=portal_left,
                            portal_right=portal_right,
                            portal_idx=i,
                            portal=self.portals[i],
                            path_so_far=list(path),
                            description=(
                                f"Target T crosses Right funnel line at ({corner[0]:.1f}, {corner[1]:.1f}). "
                                f"Apex moves next."
                            ),
                            is_complete=False,
                            path_length=self._calculate_path_length(path),
                            dotted_left=t,
                            is_crossing_step=True,
                            crossing_line=(apex, t),
                            crossed_segment=(apex, corner),
                            crossing_point=corner,
                            crossing_side="left",
                        )
                    )
                    apex = corner
                    if not _peq(path[-1], apex):
                        path.append(apex)
                    i = right_idx + 1
                    emit_reopen_after_apex_move(i, corner)
                    i += 1
                    continue

                else:
                    # Target T lies inside the funnel: narrow both funnel lines directly to T
                    portal_left = t
                    portal_right = t
                    left_idx = i
                    right_idx = i
                    raw_states.append(
                        FunnelState(
                            step_number=len(raw_states),
                            total_steps=0,
                            apex=apex,
                            portal_left=portal_left,
                            portal_right=portal_right,
                            portal_idx=i,
                            portal=self.portals[i],
                            path_so_far=list(path),
                            description=(
                                f"Portal {i} (Target T): Funnel narrows directly onto Target T."
                            ),
                            is_complete=False,
                            path_length=self._calculate_path_length(path),
                        )
                    )
                    i += 1
                    continue

            # --- Intermediate Portal i ---
            dotted_l: Optional[Point] = None
            dotted_r: Optional[Point] = None
            dotted_l_path: List[Point] = []
            dotted_r_path: List[Point] = []
            actions: List[str] = []

            # 1. Check Right endpoint (new_r)
            if _peq(apex, portal_right):
                if not _peq(apex, new_r):
                    portal_right = new_r
                    actions.append("Right opened")
                right_idx = i
            elif _peq(new_r, portal_right):
                right_idx = i
            elif cross2d(apex, portal_right, new_r) >= -EPSILON:
                # Tightens right side — check if it crosses over left funnel edge
                if not _peq(apex, portal_left) and cross2d(apex, portal_left, new_r) >= -EPSILON:
                    corner = portal_left
                    raw_states.append(
                        FunnelState(
                            step_number=len(raw_states),
                            total_steps=0,
                            apex=apex,
                            portal_left=portal_left,
                            portal_right=portal_right,
                            portal_idx=i,
                            portal=self.portals[i],
                            path_so_far=list(path),
                            description=(
                                f"Portal {i}: Right edge crosses Left funnel line at "
                                f"({corner[0]:.1f}, {corner[1]:.1f}). Apex moves next."
                            ),
                            is_complete=False,
                            path_length=self._calculate_path_length(path),
                            dotted_right=new_r,
                            is_crossing_step=True,
                            crossing_line=(apex, new_r),
                            crossed_segment=(apex, corner),
                            crossing_point=corner,
                            crossing_side="right",
                        )
                    )
                    apex = corner
                    if not _peq(path[-1], apex):
                        path.append(apex)
                    i = left_idx + 1
                    emit_reopen_after_apex_move(i, corner)
                    i += 1
                    continue
                else:
                    portal_right = new_r
                    right_idx = i
                    actions.append("Right narrowed")
            else:
                # Would widen right side -> keep portal_right, mark polygon path from portal_right to new_r
                dotted_r = new_r
                dotted_r_path = self._get_boundary_path(portal_right, new_r, direction=1)
                actions.append("Right widens (dotted red)")

            # 2. Check Left endpoint (new_l)
            if _peq(apex, portal_left):
                if not _peq(apex, new_l):
                    portal_left = new_l
                    actions.append("Left opened")
                left_idx = i
            elif _peq(new_l, portal_left):
                left_idx = i
            elif cross2d(apex, portal_left, new_l) <= EPSILON:
                # Tightens left side — check if it crosses over right funnel edge
                if not _peq(apex, portal_right) and cross2d(apex, portal_right, new_l) <= EPSILON:
                    corner = portal_right
                    raw_states.append(
                        FunnelState(
                            step_number=len(raw_states),
                            total_steps=0,
                            apex=apex,
                            portal_left=portal_left,
                            portal_right=portal_right,
                            portal_idx=i,
                            portal=self.portals[i],
                            path_so_far=list(path),
                            description=(
                                f"Portal {i}: Left edge crosses Right funnel line at "
                                f"({corner[0]:.1f}, {corner[1]:.1f}). Apex moves next."
                            ),
                            is_complete=False,
                            path_length=self._calculate_path_length(path),
                            dotted_left=new_l,
                            is_crossing_step=True,
                            crossing_line=(apex, new_l),
                            crossed_segment=(apex, corner),
                            crossing_point=corner,
                            crossing_side="left",
                        )
                    )
                    apex = corner
                    if not _peq(path[-1], apex):
                        path.append(apex)
                    i = right_idx + 1
                    emit_reopen_after_apex_move(i, corner)
                    i += 1
                    continue
                else:
                    portal_left = new_l
                    left_idx = i
                    actions.append("Left narrowed")
            else:
                # Would widen left side -> keep portal_left, mark polygon path from portal_left to new_l
                dotted_l = new_l
                dotted_l_path = self._get_boundary_path(portal_left, new_l, direction=-1)
                actions.append("Left widens (dotted blue)")

            summary = ", ".join(actions) if actions else "No funnel update"
            raw_states.append(
                FunnelState(
                    step_number=len(raw_states),
                    total_steps=0,
                    apex=apex,
                    portal_left=portal_left,
                    portal_right=portal_right,
                    portal_idx=i,
                    portal=self.portals[i],
                    path_so_far=list(path),
                    description=f"Portal {i}: {summary}.",
                    is_complete=False,
                    path_length=self._calculate_path_length(path),
                    dotted_left=dotted_l,
                    dotted_right=dotted_r,
                    dotted_left_path=dotted_l_path,
                    dotted_right_path=dotted_r_path,
                )
            )
            i += 1

        # Finalize shortest path to Target T
        if not _peq(path[-1], t):
            path.append(t)

        final_length = self._calculate_path_length(path)
        raw_states.append(
            FunnelState(
                step_number=len(raw_states),
                total_steps=0,
                apex=t,
                portal_left=t,
                portal_right=t,
                portal_idx=num_portals - 1,
                portal=self.portals[-1],
                path_so_far=list(path),
                description="Shortest path complete!",
                is_complete=True,
                path_length=final_length,
            )
        )

        total_steps = len(raw_states)
        for s_idx, st in enumerate(raw_states):
            st.step_number = s_idx
            st.total_steps = total_steps

        self.states = raw_states
