import math
import pytest
from integration.adapters.tracecoder import _yaw

def test_rgbd_heading():
    assert _yaw(dict(w=1,x=0,y=0,z=0))==0
    assert _yaw(dict(w=.5**.5,x=0,y=0,z=.5**.5))==pytest.approx(math.pi/2)
    assert _yaw(.25)==.25
    with pytest.raises(ValueError):
        _yaw(dict(w=0,x=0,y=0,z=0))
