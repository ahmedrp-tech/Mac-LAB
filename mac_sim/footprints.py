"""Axis-aligned footprints for the straight test course, in metres."""
EGO_HALF_LENGTH = 2.3
EGO_HALF_WIDTH = .95
ACTOR_FOOTPRINTS = {'pedestrian': (.2, .27), 'cyclist': (.82, .32), 'unknown': (.56, .775)}


def actor_shape(kind):
    return ACTOR_FOOTPRINTS.get(kind, (EGO_HALF_LENGTH,EGO_HALF_WIDTH))


def overlap_window(start, end, reach):
    velocity=end-start
    if velocity==0:
        return (0.,1.) if abs(start)<=reach else (1.,0.)
    enter=(-reach-start)/velocity
    leave=(reach-start)/velocity
    return max(0.,min(enter,leave)),min(1.,max(enter,leave))


def swept_contact(z0,z1,x0,x1,half_length,half_width):
    longitudinal=overlap_window(z0,z1,EGO_HALF_LENGTH+half_length)
    lateral=overlap_window(x0,x1,EGO_HALF_WIDTH+half_width)
    return max(longitudinal[0],lateral[0])<=min(longitudinal[1],lateral[1])
