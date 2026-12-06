# Listen for this build’s sandbox events without launching an unprotected log reader.
# Keep this process inside the same write restrictions as the worker.

"""Read only tagged kernel denial events; no unsandboxed `log` process needed.

Uses runtime-discovered Apple LoggingSupport interfaces. Missing interfaces,
stream invalidation or dropped events are fatal; the mandatory real-denial
self-test verifies delivery before any dependency build is permitted.
"""


import ctypes as C


import json, os, sys, time

objc=C.CDLL('/usr/lib/libobjc.A.dylib')
objc.objc_getClass.argtypes=[C.c_char_p];objc.objc_getClass.restype=C.c_void_p
objc.sel_registerName.argtypes=[C.c_char_p];objc.sel_registerName.restype=C.c_void_p
C.CDLL('/System/Library/Frameworks/Foundation.framework/Foundation')
C.CDLL('/System/Library/PrivateFrameworks/LoggingSupport.framework/LoggingSupport')
libsystem=C.CDLL('/usr/lib/libSystem.B.dylib')
keep=[]


def send(obj,selector,restype=C.c_void_p,args=(),types=()):
    method=C.CFUNCTYPE(restype,C.c_void_p,C.c_void_p,*types)(('objc_msgSend',objc))
    return method(obj,objc.sel_registerName(selector.encode()),*args)
def cls(name):
    value=objc.objc_getClass(name.encode())
    if not value:raise RuntimeError('Required log-stream class unavailable: '+name)
    return value
def string(value):return send(cls('NSString'),'stringWithUTF8String:',args=(value.encode(),),types=(C.c_char_p,))
def output(value):
    os.write(1,(json.dumps(value,separators=(',',':'))+'\n').encode())



class Descriptor(C.Structure):
    _fields_=[('reserved',C.c_ulong),('size',C.c_ulong),('signature',C.c_char_p)]
class Block(C.Structure):
    _fields_=[('isa',C.c_void_p),('flags',C.c_int),('reserved',C.c_int),('invoke',C.c_void_p),('descriptor',C.POINTER(Descriptor))]
def block(callback,types,signature):
    invoke=C.CFUNCTYPE(None,C.c_void_p,*types)(callback)
    desc=Descriptor(0,C.sizeof(Block),signature)
    isa=C.addressof(C.c_void_p.in_dll(libsystem,'_NSConcreteGlobalBlock'))
    value=Block(isa,(1<<28)|(1<<30),0,C.cast(invoke,C.c_void_p),C.pointer(desc))
    keep.extend([invoke,desc,value])
    return C.cast(C.pointer(value),C.c_void_p)

def main():
    token=sys.argv[1]
    
    
    if not token.startswith('FFM_') or not token[4:].isalnum():raise ValueError('Invalid policy token')
    pool=send(send(cls('NSAutoreleasePool'),'alloc'),'init');keep.append(pool)
    stream=send(send(cls('OSLogEventLiveStream'),'alloc'),'init')
    required=['setFilterPredicate:','setEventHandler:','setInvalidationHandler:','setDroppedEventHandler:','setFlags:','activate']
    for selector in required:
        if not send(stream,'respondsToSelector:',C.c_bool,(objc.sel_registerName(selector.encode()),),(C.c_void_p,)):
            raise RuntimeError('Required observer method unavailable: '+selector)
    values=send(cls('NSArray'),'arrayWithObject:',args=(string(token),),types=(C.c_void_p,))
    predicate=send(cls('NSPredicate'),'predicateWithFormat:argumentArray:',args=(string("process == 'kernel' AND eventMessage CONTAINS %@"),values),types=(C.c_void_p,C.c_void_p))
    send(stream,'setFilterPredicate:',None,(predicate,),(C.c_void_p,))
    def event(_block,event):
        try:
            message=send(event,'composedMessage')
            text=send(message,'UTF8String',C.c_char_p).decode('utf-8','replace')
            if token not in text or 'deny(' not in text:raise RuntimeError('Unexpected filtered event')
            output({'denial':text})
        except BaseException:
            output({'error':'event_decode_failed'});os._exit(70)
    def invalid(_block,reason,position):
        output({'error':'stream_invalidated','reason':reason});os._exit(71)
    def dropped(_block,entry):
        output({'error':'events_dropped'});os._exit(72)
    for selector,callback,types,signature in [
        ('setEventHandler:',event,(C.c_void_p,),b'v@?@'),
        ('setInvalidationHandler:',invalid,(C.c_int,C.c_void_p),b'v@?i@'),
        ('setDroppedEventHandler:',dropped,(C.c_void_p,),b'v@?@')]:
        send(stream,selector,None,(block(callback,types,signature),),(C.c_void_p,))
    send(stream,'setFlags:',None,(3,),(C.c_ulonglong,))
    send(stream,'activate',None)
    output({'ready':True})
    loop=send(cls('NSRunLoop'),'currentRunLoop');last=0
    while True:
        date=send(cls('NSDate'),'dateWithTimeIntervalSinceNow:',args=(0.2,),types=(C.c_double,))
        send(loop,'runUntilDate:',None,(date,),(C.c_void_p,))
        now=time.monotonic()
        if now-last>=1:output({'heartbeat':now});last=now



if __name__=='__main__':
    try:main()
    except BaseException as e:output({'error':str(e)});sys.exit(1)
