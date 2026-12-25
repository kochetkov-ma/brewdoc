"""Check native page promises and sticky observability after public capability changes."""

import json
import time

import pytest

from brewdoc.htmljs import render
from test_html_js import AVAILABLE
from test_html_js_a10 import facts_of
from test_html_js_bootstrap import page_context

pytestmark = pytest.mark.skipif(not AVAILABLE, reason="The pinned engine is unavailable.")

UNKNOWN = "promise_completion_unobservable"
# Keeps the engine's own functions, so a test can store the accessors of `Promise` under another name unnoticed.
RENAME = """(()=>{const read=Object.getOwnPropertyDescriptor,define=Object.defineProperty,create=Object.create;
globalThis.renamed=()=>{const own=read(globalThis,'Promise'),target=create(null);define(target,'other',own);return [target,own]}})();"""


def test_untouched_promises_keep_the_language_and_let_the_page_settle():
    # GIVEN a page that only uses promises, looks at them and makes calls that must fail
    describe = """const describe=(owner,name)=>{const own=Object.getOwnPropertyDescriptor(owner,name);
return [own.value===Object.getPrototypeOf(Promise.prototype)[name],own.writable,own.configurable,own.enumerable]};"""
    refused = """const intrinsic=TypeError;let calls=0,name=null,own=false;globalThis.TypeError=function(){calls++;return new Error('forged')};
try{%s}catch(error){name=error.name;own=error instanceof intrinsic}finally{globalThis.TypeError=intrinsic}return [name,own,calls]"""
    key = "const key={[Symbol.toPrimitive](){calls++;return 'Promise'}};"
    cases = {
        "frozen": ("""const base=Object.getPrototypeOf(Promise);return [Object.isFrozen(Promise),Object.isFrozen(base),
Object.isFrozen(base.prototype),base.prototype===Object.getPrototypeOf(Promise.prototype)]""", [True] * 4),
        "members": (describe + "return ['then','catch','finally','constructor',Symbol.toStringTag].map(name=>describe(Promise.prototype,name))",
                    [[True, True, True, False]] * 3 + [[False, True, True, False], [True, False, True, False]]),
        "values": ("globalThis.Promise=Promise;return [await Promise.resolve(42),await new Promise(resolve=>resolve(7))]", [42, 7]),
        "subclass": ("""class Derived extends Promise{}const promise=Derived.resolve(42),next=promise.then(value=>value+1);
return [await next,promise instanceof Derived,next instanceof Derived,Object.prototype.toString.call(promise)]""",
                     [43, True, True, "[object Promise]"]),
        "species": ("""class Derived extends Promise{static get [Symbol.species](){return Promise}}
const next=new Derived(resolve=>resolve(7)).then(value=>value+1);return [await next,next instanceof Derived,next instanceof Promise]""",
                    [8, False, True]),
        "handled-failures": ("""const name=error=>error.name;return [await new Promise(()=>{throw new Error('private')}).catch(name),
await Promise.reject(new RangeError('private')).catch(name)]""", ["Error", "RangeError"]),
        "wrong-executor": ("try{new Promise(7)}catch(error){return error.name}", "TypeError"),
        "symbol-key": ("""const token=Symbol('token'),hints=[],key={[Symbol.toPrimitive](hint){hints.push(hint);return token}};
return [Object.getOwnPropertyDescriptor({[token]:7},key).value,hints]""", [7, ["string"]]),
        "protected": ("""const base=Object.getPrototypeOf(Promise),{resolve}=base,{then}=base.prototype;
const {stringify}=JSON,{get}=Map.prototype;try{base.resolve=base.prototype.then=JSON.stringify=Map.prototype.get=()=>'forged'}catch{}
return [base.resolve===resolve,base.prototype.then===then,JSON.stringify===stringify,Map.prototype.get===get]""", [True] * 4),
        **{name: (refused % (key + code), ["TypeError", True, 0]) for name, code in {
            "call-without-new": "Promise(()=>{calls++})",
            "object-read-of-null": "Object.getOwnPropertyDescriptor(null,key)",
            "reflect-read-of-a-number": "Reflect.getOwnPropertyDescriptor(7,key)",
            "definition-on-a-number": "Object.defineProperty(7,key,{value:1})",
            "getter-of-null": "Object.prototype.__lookupGetter__.call(null,key)",
            "getter-that-is-a-number": "Object.prototype.__defineGetter__.call({},key,7)",
        }.items()},
    }
    # WHEN one page runs every case
    facts = facts_of({name: code for name, (code, _) in cases.items()})
    # THEN each result is the one of the language, and nothing marks the page as unknown
    assert facts == {name: expected for name, (_, expected) in cases.items()}, "promises must follow the language"


def test_changed_promises_work_as_the_page_expects_and_leave_the_result_partial():
    # GIVEN a page that replaces, restores and inspects its promises, then loads a text
    restored = """const original=Promise,own=Object.getOwnPropertyDescriptor(globalThis,'Promise');
const replacement=function(){this.then=()=>this};%s;const pending=new globalThis.Promise(()=>{});const changed=pending instanceof replacement;
%s;return [changed,Promise===original]"""
    back = "Object.defineProperty(globalThis,'Promise',own)"
    member = """const own=Promise.prototype,original=own.then,descriptor=Object.getOwnPropertyDescriptor(own,'then'),other=function(){};
%s;return [changed,own.then===original,Object.isFrozen(Object.getPrototypeOf(own))]"""
    cases = {
        "assigned": (restored % ("globalThis.Promise=replacement", "globalThis.Promise=original"), [True, True]),
        "defined": (restored % ("Object.defineProperty(globalThis,'Promise',{value:replacement,configurable:true})", back), [True, True]),
        "defined-by-reflect": (restored % ("Reflect.defineProperty(globalThis,'Promise',{value:replacement,configurable:true})", back),
                               [True, True]),
        "defined-together": (restored % ("Object.defineProperties(globalThis,{Promise:{value:replacement,configurable:true}})",
                                         "Object.defineProperties(globalThis,{Promise:own})"), [True, True]),
        "defined-as-getter": (restored % ("Object.prototype.__defineGetter__.call(new Proxy(globalThis,{}),'Promise',()=>replacement)", back),
                              [True, True]),
        "defined-as-setter": ("""const own=Object.getOwnPropertyDescriptor(globalThis,'Promise');let seen=null;
Object.prototype.__defineSetter__.call(globalThis,'Promise',value=>{seen=value});globalThis.Promise=7;%s;return seen""" % back, 7),
        "deleted": ("""const original=Promise,own=Object.getOwnPropertyDescriptor(globalThis,'Promise');const removed=delete globalThis.Promise;
const absent=typeof globalThis.Promise;%s;return [removed,absent,Promise===original]""" % back, [True, "undefined", True]),
        "inspected": ("""return [globalThis,new Proxy(globalThis,{})].map(target=>{const own=Object.getOwnPropertyDescriptor(target,'Promise');
const same=other=>other.get===own.get&&other.set===own.set;return [typeof own.get,typeof own.set,own.configurable,own.enumerable,
own.get.call(target)===Promise,same(Reflect.getOwnPropertyDescriptor(target,'Promise')),same(Object.getOwnPropertyDescriptors(target).Promise),
Object.prototype.__lookupGetter__.call(target,'Promise')===own.get,Object.prototype.__lookupSetter__.call(target,'Promise')===own.set]})""",
                      [["function", "function", True, False] + [True] * 5] * 2),
        "member-assigned": (member % "own.then=other;const changed=own.then===other;own.then=original", [True] * 3),
        "member-defined": (member % "Object.defineProperty(own,'then',{...descriptor,value:other});const changed=own.then===other;"
                                    "Object.defineProperty(own,'then',descriptor)", [True] * 3),
        "member-deleted": (member % "delete own.then;const changed=!Object.hasOwn(own,'then');Object.defineProperty(own,'then',descriptor)",
                           [True] * 3),
        "member-shadowed": (member % "const one=Promise.resolve(7);one.then=other;const changed=one.then===other;delete one.then", [True] * 3),
        "parent-changed": (member % "const base=Object.getPrototypeOf(own);Object.setPrototypeOf(own,{});"
                                    "const changed=Object.getPrototypeOf(own)!==base;Object.setPrototypeOf(own,base)", [True] * 3),
        "accessor-receivers": ("""const own=Promise.prototype,one=Promise.resolve(7);let seen;Object.defineProperty(own,'receiver',{configurable:true,
get(){return this},set(value){seen=this}});const read=[own.receiver===own,one.receiver===one];own.receiver=1;read.push(seen===own);
one.receiver=1;read.push(seen===one,delete own.receiver);return read""", [True] * 5),
        "coerced-key": ("""const hints=[];const key={[Symbol.toPrimitive](hint){hints.push(hint);return 'Promise'}};
return [typeof Object.getOwnPropertyDescriptor({},key),typeof Reflect.getOwnPropertyDescriptor({},key),hints]""",
                        ["undefined", "undefined", ["string", "string"]]),
        "sealed": ("Object.preventExtensions(Promise.prototype);return Object.isExtensible(Promise.prototype)", False),
        "fetch-without-page-promises": ("""const answer=fetch('/data');globalThis.Promise=function(){};
return await (await answer).text()""", "guarded"),
    }
    # WHEN one page runs every case
    facts = facts_of({name: code for name, (code, _) in cases.items()}, lambda request: {"body": b"guarded"},
                     status="partial", categories=(UNKNOWN,))
    # THEN each change works, the host still delivers, and one entry says that the completion is unknown
    assert facts == {name: expected for name, (_, expected) in cases.items()}, "changed promises must work and stay marked"


@pytest.mark.parametrize("changes", [
    {"assigned-and-restored": "const own=Promise;globalThis.Promise=7;globalThis.Promise=own", "deleted": "delete globalThis.Promise",
     "defined-together": "Object.defineProperties(globalThis,{Promise:{value:7}})",
     "object-definition": "Object.defineProperty({},'Promise',{value:7})", "reflect-definition": "Reflect.defineProperty({},'Promise',{value:7})",
     "legacy-getter": "Object.prototype.__defineGetter__.call({},'Promise',()=>7)",
     "legacy-setter": "Object.prototype.__defineSetter__.call({},'Promise',()=>7)"},
    {"object-read": "Object.getOwnPropertyDescriptor({},'Promise')", "reflect-read": "Reflect.getOwnPropertyDescriptor({},'Promise')",
     "map-read": "Object.getOwnPropertyDescriptors({Promise:7})", "getter-lookup": "Object.prototype.__lookupGetter__.call({},'Promise')",
     "renamed-read": "const [target,own]=renamed();if(Object.getOwnPropertyDescriptor(target,'other').get!==own.get)throw 7",
     "renamed-map-read": "const [target,own]=renamed();if(Object.getOwnPropertyDescriptors(target).other.set!==own.set)throw 7",
     "renamed-getter-lookup": "const [target,own]=renamed();if(Object.prototype.__lookupGetter__.call(target,'other')!==own.get)throw 7",
     "renamed-setter-lookup": "const [target,own]=renamed();if(Object.prototype.__lookupSetter__.call(target,'other')!==own.set)throw 7"},
    {"assigned-member": "Promise.prototype.then=7", "shadowed-member": "Promise.resolve(7).then=7",
     "defined-member": "Object.defineProperty(Promise.prototype,'other',{value:7})", "deleted-member": "delete Promise.prototype.then",
     "parent": "Object.setPrototypeOf(Promise.prototype,{})", "sealed": "Object.preventExtensions(Promise.prototype)"},
], ids=["constructor", "accessors", "members"])
def test_each_change_of_promises_alone_marks_the_completion_as_unknown(changes):
    # GIVEN one fresh page for each change, because the mark never goes away
    def marks(change):
        """Return the marks before the change, after a harmless step and after the change."""
        with page_context(RENAME) as native:
            seen = [json.loads(native.call("__smallErrors"))]
            for code in ("renamed();", change):
                native.eval("{" + code + "}", "page")
                seen.append(json.loads(native.call("__smallErrors")))
            return seen

    # WHEN the page makes only this change
    seen = {name: marks(change) for name, change in changes.items()}
    # THEN the change alone sets the mark
    assert seen == {name: [[], [], [{"category": UNKNOWN}]] for name in changes}, "no change of promises may stay unnoticed"


def test_unfinished_subclass_and_unhandled_rejection_are_counted():
    # GIVEN one subclass promise that never ends and one rejection without a handler
    source = """<html><body><p>article</p><script>class Derived extends Promise{}new Derived(()=>{});
Promise.reject(new Error('private'))</script></body></html>"""
    # WHEN the page is captured
    captured = render(source, "https://fixture.test/", None, time.monotonic() + 10, soft_window=1)
    # THEN the engine counts the promise and names the failure without its text
    assert (captured["html"], captured["capture_status"], captured["errors"], captured["pending"]) == (
        source, "partial", [{"category": "unhandled_promise_rejection", "resource_url": None}],
        {"requests": 0, "timers": 0, "modules": 0, "promises": 1, "jobs": False},
    ), "an unfinished promise must be counted, and a rejection must not publish its text"
