"""One nonblocking datagram-style local send, for the JARVIS DEV lab only.

Linux unnamed AF_UNIX SOCK_SEQPACKET. No listen/bind/address/remote access.
This is handed a connected FD by its test harness, never by a request.
"""
import socket

MAX_FRAME=16384


class CannotEmit(RuntimeError):
    """No automatic second attempt, even if send outcome was uncertain."""


def checked_frame(status,headers,body,expected_headers):
    if (status!=200 or headers!=expected_headers or type(body) is not bytes or not body):
        raise CannotEmit("FRAME_REJECTED")
    if len(body)>MAX_FRAME:
        raise CannotEmit("FRAME_LIMIT")
    head="HTTP/1.1 200 OK\r\n"
    if any(type(k) is not str or type(v) is not str or
           not k or not v or "\r" in k+v or "\n" in k+v or ":" in k or
           k.lower()=="content-length" for k,v in headers):
        raise CannotEmit("FRAME_REJECTED")
    head+="".join(k+": "+v+"\r\n" for k,v in headers)
    head+=f"Content-Length: {len(body)}\r\n\r\n"
    frame=head.encode("ascii")+body
    if len(frame)>MAX_FRAME:
        raise CannotEmit("FRAME_LIMIT")
    return frame


class SingleSend:
    def __init__(self,endpoint,headers):
        if (endpoint.family!=socket.AF_UNIX or
                endpoint.getsockopt(socket.SOL_SOCKET,socket.SO_TYPE)!=socket.SOCK_SEQPACKET
                or endpoint.getsockname()!="" or endpoint.getpeername()!=""):
            raise CannotEmit("UNNAMED_CONNECTED_SEQPACKET_REQUIRED")
        self.socket=endpoint
        self.headers=headers
        self.attempted=False
        self.kernel_sends=0

    def emit(self,status,headers,body):
        # Consume BEFORE the first send. Never loop or wait inside NativeRelease's lock.
        if self.attempted:
            raise CannotEmit("ALREADY_ATTEMPTED")
        self.attempted=True
        frame=checked_frame(status,headers,body,self.headers)
        self.kernel_sends+=1
        sent=self.socket.send(frame,socket.MSG_DONTWAIT | socket.MSG_NOSIGNAL)
        if sent!=len(frame):
            raise CannotEmit("SEND_INDETERMINATE")
        return {"bytes_queued":sent}
