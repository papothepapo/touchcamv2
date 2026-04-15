from touchcam.pointer import PointerController


_pointer = PointerController()


def mousemove(posx, posy):
    _pointer.move_to(posx, posy)


def mousedown(posx, posy):
    _pointer.mouse_down(posx, posy)


def mouseup(posx=None, posy=None):
    _pointer.mouse_up(posx, posy)
