from motion import *
import socket,pytest

def test_limit():
    assert decode(b'[-1,0,0,0]')==(1,0,0,0)
    assert decode(b'[0,1,0,0]')[0]==pytest.approx(math.cos(math.pi/8))
    assert compose([1,0,0,0],[0,1,0,0])==[0,1,0,0]

@pytest.mark.parametrize('line',[b'[NaN,0,0,0]',b'{}',b'[0,0,0,0]',b'[true,0,0,0]'])
def test_invalid(line):
    with pytest.raises(ValueError):
        decode(line)

def test_loop():
    with Receiver(('127.0.0.1',0),Handler) as s:
        t=threading.Thread(target=s.handle_request)
        t.start()
        with socket.create_connection(s.server_address) as client:
            for msg,active in [(b'[1,0,0,0]',True),(b'stop',False),(b'[1,0,0,0]',True)]:
                client.sendall(msg+b'\n')
                time.sleep(.06)
                assert bool(s.current())==active
            time.sleep(.24)
            assert s.current() is None
        t.join(1)
        assert not t.is_alive()
