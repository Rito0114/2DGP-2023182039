import random
import math

import py_trees

from pico2d import load_image, load_font, draw_rectangle, get_canvas_width, get_canvas_height

import common
import game_framework
import game_world

# 좀비 달리기 속력: km/h -> 픽셀/초
PIXEL_PER_METER = (10.0 / 0.3)  # 10 pixel 30 cm
RUN_SPEED_KMPH = 10.0  # Km / Hour
RUN_SPEED_MPM = (RUN_SPEED_KMPH * 1000.0 / 60.0)
RUN_SPEED_MPS = (RUN_SPEED_MPM / 60.0)
RUN_SPEED_PPS = (RUN_SPEED_MPS * PIXEL_PER_METER)

# 좀비 애니메이션 속도: 0.5초에 10프레임
TIME_PER_ACTION = 0.5
ACTION_PER_TIME = 1.0 / TIME_PER_ACTION
FRAMES_PER_ACTION = 10

ANIMATION_NAMES = ['Walk', 'Idle']


class SetPatrolLocation(py_trees.behaviour.Behaviour):
    def __init__(self, zombie, name="SetPatrolLocation"):
        super().__init__(name=name)
        self.zombie = zombie

    def update(self):
        x, y = self.zombie.patrol_locations[self.zombie.patrol_index]
        self.zombie.blackboard.set("target", (x, y))
        self.zombie.tx, self.zombie.ty = x, y
        return py_trees.common.Status.SUCCESS


class AdvancePatrol(py_trees.behaviour.Behaviour):
    def __init__(self, zombie, name="AdvancePatrol"):
        super().__init__(name=name)
        self.zombie = zombie

    def update(self):
        self.zombie.patrol_index = (self.zombie.patrol_index + 1) % len(self.zombie.patrol_locations)
        return py_trees.common.Status.SUCCESS


class IsBoyNear(py_trees.behaviour.Behaviour):
    def __init__(self, zombie, distance=7.0, name="IsBoyNear"):
        super().__init__(name=name)
        self.zombie = zombie
        self.distance = distance

    def update(self):
        boy = common.boy
        if boy is not None and math.hypot(boy.x - self.zombie.x, boy.y - self.zombie.y) <= self.distance * PIXEL_PER_METER:
            return py_trees.common.Status.SUCCESS
        return py_trees.common.Status.FAILURE


class MoveTo(py_trees.behaviour.Behaviour):
    def __init__(self, zombie, name="MoveTo", target=None):
        super().__init__(name=name)
        self.zombie = zombie
        self.target = target

    def update(self):
        if self.target is not None:
            tx, ty = self.target()
            self.zombie.blackboard.set("target", (tx, ty))
        else:
            tx, ty = self.zombie.tx, self.zombie.ty

        dx = tx - self.zombie.x
        dy = ty - self.zombie.y
        distance = math.hypot(dx, dy)

        if distance < 2.0:
            self.zombie.speed = 0.0
            self.zombie.state = 'Idle'
            return py_trees.common.Status.SUCCESS

        step = min(RUN_SPEED_PPS * game_framework.frame_time, distance)
        self.zombie.dir = math.atan2(dy, dx)
        self.zombie.x += dx / distance * step
        self.zombie.y += dy / distance * step
        self.zombie.speed = RUN_SPEED_PPS
        self.zombie.state = 'Walk'
        return py_trees.common.Status.RUNNING


class Zombie:
    images = None
    font = None
    marker_image = None

    def load_images(self):
        if Zombie.images is None:
            Zombie.images = {
                name: [load_image(f'./zombie/{name} ({i}).png') for i in range(1, 11)]
                for name in ANIMATION_NAMES
            }
            Zombie.font = load_font('ENCR10B.TTF', 40)
            Zombie.marker_image = load_image('hand_arrow.png')

    def __init__(self, x=None, y=None):
        self.load_images()
        self.x = x if x is not None else random.randint(100, get_canvas_width() - 100)
        self.y = y if y is not None else random.randint(100, get_canvas_height() - 100)
        self.dir = 0.0  # 이동 방향 (라디안)
        self.speed = 0.0
        self.frame = random.randint(0, 9)
        self.state = 'Idle'
        self.ball_count = 0  # 주운 공의 개수

        self.tx, self.ty = 1000, 1000  # 목표 위치

        self.patrol_locations = [(43, 274), (1118, 274), (1050, 494), (575, 804), (235, 991), (575, 804), (1050, 494),
                                 (1118, 274)]
        self.patrol_index = 0

        self.blackboard = py_trees.blackboard.Client(name="Zombie")
        self.blackboard.register_key(key="target", access=py_trees.common.Access.WRITE)
        self.blackboard.set("target", (1000, 1000))

        chase = py_trees.composites.Sequence(name="Chase Boy", memory=False)
        chase.add_children([IsBoyNear(self), MoveTo(self, target=self.get_boy_position)])

        patrol = py_trees.composites.Sequence(name="Patrol", memory=True)
        patrol.add_children([SetPatrolLocation(self), MoveTo(self), AdvancePatrol(self)])

        self.behavior_tree = py_trees.composites.Selector(name="Chase or Patrol", memory=False)
        self.behavior_tree.add_children([chase, patrol])
        self.previous_status = py_trees.common.Status.INVALID

    def get_boy_position(self):
        if common.boy is None:
            return self.x, self.y
        return common.boy.x, common.boy.y

    def update(self):
        dt = game_framework.frame_time
        self.frame = (self.frame + FRAMES_PER_ACTION * ACTION_PER_TIME * dt) % FRAMES_PER_ACTION

        for _ in self.behavior_tree.tick():
            pass

        status = self.behavior_tree.status
        if status != self.previous_status:
            print(f'[Zombie BT] target={self.blackboard.get("target")} position=({self.x:.0f}, {self.y:.0f})')
            print(py_trees.display.ascii_tree(self.behavior_tree, show_status=True))
            self.previous_status = status

    def draw(self):
        image = Zombie.images[self.state][int(self.frame)]
        if math.cos(self.dir) < 0:  # 왼쪽을 향하고 있으면 좌우 반전
            image.composite_draw(0, 'h', self.x, self.y, 100, 100)
        else:
            image.draw(self.x, self.y, 100, 100)
        Zombie.font.draw(self.x - 10, self.y + 60, f'{self.ball_count}', (0, 0, 255))
        target_x, target_y = self.blackboard.get("target")
        Zombie.marker_image.draw(target_x + 25, target_y - 25)  # 목표 위치 표시
        draw_rectangle(*self.get_bb())

    # 바운딩 박스: (left, bottom, right, top)
    def get_bb(self):
        return self.x - 50, self.y - 50, self.x + 50, self.y + 50

    def handle_collision(self, group, other):
        if group == 'zombie:ball':
            self.ball_count += 1
