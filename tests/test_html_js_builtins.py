"""Page code may reuse a built-in name on its own objects, while every built-in stays as it was."""

import json
import re
import time

import pytest

from brewdoc.htmljs import render
from test_html_js_content import IDLE, native_supported

pytestmark = native_supported
STRICT = pytest.mark.parametrize("mode", ["'use strict';", ""], ids=["strict", "sloppy"])
OWNERS = """({Object:Object.prototype,Array:Array.prototype,Map:Map.prototype,Set:Set.prototype,
  WeakSet:WeakSet.prototype,Function:Function.prototype,NativePromise:Object.getPrototypeOf(Promise.prototype),
  arrayIterator:Object.getPrototypeOf([].values()),mapIterator:Object.getPrototypeOf(new Map().keys()),
  setIterator:Object.getPrototypeOf(new Set().keys()),stringIterator:Object.getPrototypeOf(''[Symbol.iterator]()),
  iterator:Object.getPrototypeOf(Object.getPrototypeOf([].values())),ObjectStatic:Object,ArrayStatic:Array,
  MapStatic:Map,JSON,Node:Node.prototype,Element:Element.prototype,HTMLElement:HTMLElement.prototype,
  Document:Document.prototype,EventTarget:EventTarget.prototype})"""


def capture(script):
    """Run one page script and return the capture with the JSON that `out` received."""
    source = "<html><body><p>pending</p><script>const out=value=>document.querySelector('p').textContent=" \
             "JSON.stringify(value);</script><script>%s</script></body></html>" % script
    captured = render(source, "https://site.test/", lambda request: None, time.monotonic() + 10, soft_window=5)
    text = re.search("<p>(.*?)</p>", captured["html"], re.S)[1]
    return captured, text


@STRICT
@pytest.mark.parametrize("code,expected", [
    ("const c=(self.chunks=self.chunks||[]),add=c.push.bind(c);c.push=x=>'hook '+x;"
     "out([c.push(1),c.length,add(2),[3].push(4)])", ["hook 1", 0, 1, 2]),
    ("function Base(){}Base.prototype={};Base.prototype.constructor=Base;Base.prototype.hasOwnProperty=()=>'own';"
     "const b=new Base();out([b.constructor===Base,b.hasOwnProperty(),({}).hasOwnProperty('x')])", [True, "own", False]),
    ("const o={};o.valueOf=()=>7;o.toString=()=>'text';out([o+1,`${o}`,Object.keys(o),`${{}}`])",
     [8, "text", ["valueOf", "toString"], "[object Object]"]),
    ("const f=()=>1;f.call=()=>'called';f.bind='bound';out([f.call(),f.bind,(()=>2).call()])", ["called", "bound", 2]),
    ("class List extends Array{}List.from=()=>'own';out([List.from([1]),Array.from([1])])", ["own", [1]]),
    ("const g=Object.create(Object.getPrototypeOf(Object.getPrototypeOf([].values())));"
     "g.next=()=>({done:true});g[Symbol.iterator]=()=>[5].values();out([[...g],[...[6]]])", [[5], [6]]),
    ("const m=new Map([[1,2]]);m.get=()=>'mine';out([m.get(1),new Map([[1,2]]).get(1)])", ["mine", 2]),
    ("const p=document.createElement('p');p.append=()=>'mine';const q=document.createElement('p');q.append('x');"
     "out([p.append(),q.textContent])", ["mine", "x"]),
    ("const o={};o.push=1;o.map=2;o.map=3;out(Object.getOwnPropertyDescriptors(o))",
     {name: {"value": value, "writable": True, "enumerable": True, "configurable": True}
      for name, value in (("push", 1), ("map", 3))}),
    # Libraries read an accessor of a built-in as plain data only if its getter carries this mark.
    ("const d=Object.getOwnPropertyDescriptor(Array.prototype,'push');"
     "out(['originalValue' in d.get,d.get.originalValue===[].push,Object.isFrozen(d.get),Object.isFrozen(d.set)])",
     [True, True, True, True]),
], ids=["webpack", "constructor", "conversion", "function", "static", "iterator", "map", "element", "descriptor",
        "library-mark"])
def test_page_code_can_reuse_a_built_in_name_on_its_own_object(mode, code, expected):
    # GIVEN code that assigns an inherited built-in name to its own object
    script = mode + "try{" + code + "}catch(e){out(String(e))}"
    # WHEN the engine runs it
    captured, text = capture(script)
    # THEN the object has its own member and the built-in still works
    assert (json.loads(text), captured["capture_status"]) == (expected, "settled"), \
        "an assignment must behave as in a browser and stay on the object that it names"


@STRICT
@pytest.mark.parametrize("write", [
    "owner[key]=forged", "Object.defineProperty(owner,key,{value:forged})", "Reflect.set(owner,key,forged)",
    "delete owner[key]", "owner.__defineGetter__(key,()=>forged)", "Object.assign(owner,{[key]:forged})",
    "Object.getOwnPropertyDescriptor(owner,key).set.call(owner,forged)",
    "owner['added'+String(key)]=forged", "Object.defineProperty(owner,'40',{set(){},get(){return forged}})",
    "Object.setPrototypeOf(owner,new Proxy({},{}))",
], ids=["assign", "define", "reflect", "delete", "getter", "object-assign", "setter", "add", "index-setter", "parent"])
def test_no_write_changes_a_built_in(mode, write):
    # GIVEN every protected built-in and one way to write to it
    script = mode + ("""const forged=()=>'forged',changed=[],owners=%s;
for(const name of Object.keys(owners)){const owner=owners[name],parent=Object.getPrototypeOf(owner),keys=Reflect.ownKeys(owner);
  const read=key=>{const d=Reflect.getOwnPropertyDescriptor(owner,key);return d&&[d.value,d.get,d.set]};
  const before=keys.map(read);
  for(const key of keys)try{%s}catch(e){}
  const after=Reflect.ownKeys(owner);
  if(after.length!==keys.length||Object.getPrototypeOf(owner)!==parent||!Object.isFrozen(owner)
    ||keys.some((key,i)=>read(key).some((value,n)=>!Object.is(value,before[i][n]))))changed.push(name)}
out([Object.keys(owners).length,changed])""" % (OWNERS, write))
    # WHEN page code tries it on every key
    captured, text = capture(script)
    # THEN nothing changed, no matter whether the write threw
    assert (json.loads(text), captured["capture_status"]) == ([21, []], "settled"), "built-ins must stay unchanged"


@pytest.mark.parametrize("patch", [
    "Object.getPrototypeOf([].values())", "Object.getPrototypeOf(new Map().keys())",
    "Object.getPrototypeOf(Object.getPrototypeOf([].values()))",
], ids=["array", "map", "base"])
def test_patched_iterator_hides_neither_errors_nor_pending_timers(patch):
    # GIVEN a failing callback, a distant timer and a page that then stops every iteration
    script = ("setTimeout(()=>{throw new Error('real')},0);setTimeout(()=>{},60000);setTimeout(()=>{const p=%s;"
              "try{p.next=p[Symbol.iterator]=()=>({done:true,value:undefined})}catch(e){}},20)" % patch)
    # WHEN the capture reports what happened
    captured, text = capture(script)
    # THEN the receipt still names the error and the waiting timer
    assert (text, captured["capture_status"], captured["errors"], captured["pending"]) == (
        "pending", "partial", [{"category": "javascript_callback_failed", "resource_url": None}],
        IDLE | {"timers": 1}), "a page must not be able to hide its own failures"
