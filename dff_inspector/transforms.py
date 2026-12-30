"""RenderWare frame transforms using row-vector affine notation."""

from .payload import DffError

IDENTITY = ((1., 0., 0., 0.), (0., 1., 0., 0.),
            (0., 0., 1., 0.), (0., 0., 0., 1.))


def affine(rows):
    """Discard the fourth column, which contains RW flags/padding."""
    return tuple(tuple(row[:3]) + (0.,) for row in rows[:3]) + (tuple(rows[3][:3]) + (1.,),)


def multiply(a, b):
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(4))
                       for j in range(4)) for i in range(4))


def frame_world_matrices(listing):
    """Compose local transforms along parent links. Reject invalid hierarchies."""
    frames = listing.frames
    result = {}
    for start in range(len(frames)):
        path = []
        visiting = set()
        current = start
        while current != -1 and current not in result:
            if current < 0 or current >= len(frames) or current in visiting:
                raise DffError(listing.offset, "invalid or cyclic frame hierarchy")
            visiting.add(current)
            path.append(current)
            current = frames[current].parent
        world = result.get(current, IDENTITY)
        for index in reversed(path):
            f = frames[index]
            local = affine(f.rotation + (f.position,))
            world = multiply(local, world)
            result[index] = world
    return tuple(result[i] for i in range(len(frames)))


def identity_residual(matrix):
    """Maximum absolute deviation from identity, without a tolerance assumption."""
    return max(abs(matrix[i][j] - IDENTITY[i][j]) for i in range(4) for j in range(4))
