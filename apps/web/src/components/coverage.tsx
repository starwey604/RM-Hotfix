import { ChevronDown } from 'lucide-react'
import { coverage, sourceQA } from '@/lib/library'

const { day, total, last, published, pending, skipped, partial, unreviewed, doubtful, awaiting } =
  coverage

export function Coverage() {
  return (
    <details className="qa-coverage">
      <summary>
        <span>
          官方公示 <b>{total}</b> 条，本站收录 <b>{published}</b> 条
        </span>
        <span>
          整题疑惑 {doubtful.length} · 待官方明确 {awaiting.length} · 本站待核实 {pending.length} ·
          已跳过 {skipped.length}
          {unreviewed.length > 0 && `、${unreviewed.length} 条待复核`}
        </span>
        <strong>
          收录说明 <ChevronDown size={15} />
        </strong>
      </summary>
      <div>
        <p>
          {day} 采集的<a href={sourceQA}>官方公示</a>共 {total} 条，最大编号为 #{last}
          。本站按答疑去重，一条答疑中只要有一个问点收录到手册，就计 1 条。
          {partial.length > 0 && `其中 ${partial.length} 条仍有部分问点待补证，已计入收录数。`}
        </p>
        <p>
          <a href="/conflicts#doubts">疑惑答复</a>
          　答复正文为空，或官方未理解、需要补充材料，整题没有明确判定。仅部分问点需要补充、已有其他问点收录的，计入已收录。
        </p>
        <p>
          <b>待官方明确</b>　已有回应，但只给出建议、转引或尚未确定具体要求。
        </p>
        <p>
          <b>本站待核实</b>　需进一步核对图示、条款适用条件或历史变动，暂未收录。
        </p>
        <p>
          <b>已跳过</b>　复核后未纳入四本手册，例如仅涉及技术评审、报名流程或资料发布时间的答疑。
        </p>
        {unreviewed.length > 0 && (
          <p>
            <b>待复核</b>　已采集，尚未完成收录判断。
          </p>
        )}
        <p>
          在<a href="/updates#qa-search">更新动态</a>中输入带 # 的编号，可查询单条答疑的收录状态。
        </p>
      </div>
    </details>
  )
}

export function CoverageHint({ number }: { number: number }) {
  if (doubtful.includes(number))
    return (
      <p className="qa-coverage-hint" role="status">
        <b>#{number}</b>　疑惑答复，整题尚无判定。{' '}
        <a href={'/conflicts#qa-' + number}>查看原问与反馈 ↗</a>
      </p>
    )
  const message = awaiting.includes(number)
    ? '待官方明确，暂未收录到手册。'
    : pending.includes(number)
      ? '本站待核实，暂未收录到手册。'
      : skipped.includes(number)
        ? '复核后已跳过，未纳入四本手册。'
        : partial.includes(number)
          ? '已收录部分问点，其他问点仍待补证。'
          : unreviewed.includes(number)
            ? '已采集，等待复核。'
            : null
  return (
    message && (
      <p className="qa-coverage-hint" role="status">
        <b>#{number}</b>　{message} <a href={sourceQA}>查看官方公示</a>
      </p>
    )
  )
}
