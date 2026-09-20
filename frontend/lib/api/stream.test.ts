import { describe, expect, it } from 'vitest';
import { reduceSseDocument } from '@/lib/api/stream';

describe('reduceSseDocument', () => {
  it('拼接可见增量，并在快照处停止', () => {
    const result = reduceSseDocument(`event: delta
data: {"text":"你","decision":{"mastery":"pass"}}

event: delta
data: {"text":"好"}

event: snapshot
data: {"assistant_message":"你好"}
`);
    expect(result.fields.text).toBe('你好');
    expect(JSON.stringify(result.fields)).not.toContain('mastery');
    expect(result.snapshot).toEqual({ assistant_message: '你好' });
    expect(result.error).toBeNull();
  });

  it('合并课纲字段，不把内部判定留在可见区', () => {
    const result = reduceSseDocument(`event: delta
data: {"title":"入门"}

event: delta
data: {"nodes":[{"node_id":"n1","order":1,"title":"第一节","lesson_script":"正文"}]}

event: delta
data: {"completion_project":"做出一个小项目","assistant_message":"收紧范围"}
`);
    expect(result.fields.title).toBe('入门');
    expect(result.fields.nodes[0]?.lesson_script).toBe('正文');
    expect(result.fields.completion_project).toBe('做出一个小项目');
    expect(result.fields.assistant_message).toBe('收紧范围');
  });

  it('按字段名拼接后端增量，并解开 done.snapshot', () => {
    const result = reduceSseDocument(`event: delta
data: {"field":"assistant_message","text":"你"}

event: delta
data: {"field":"assistant_message","text":"好"}

event: delta
data: {"field":"section_title","text":"第一节"}

event: delta
data: {"field":"lesson_script","text":"正文"}

event: done
data: {"snapshot":{"assistant_message":"你好"}}
`);
    expect(result.fields.assistant_message).toBe('你好');
    expect(result.fields.nodes[0]?.title).toBe('第一节');
    expect(result.fields.nodes[0]?.lesson_script).toBe('正文');
    expect(result.snapshot).toEqual({ assistant_message: '你好' });
  });

  it('失败事件之后不再保留为成功快照', () => {
    const result = reduceSseDocument(`event: delta
data: {"summary":"半截"}

event: error
data: {"code":"UPSTREAM_MODEL_ERROR","message":"failed"}

event: snapshot
data: {"ok":true}
`);
    expect(result.error?.code).toBe('UPSTREAM_MODEL_ERROR');
    expect(result.snapshot).toBeNull();
  });
});
