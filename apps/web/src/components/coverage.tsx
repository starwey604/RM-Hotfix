import { ChevronDown } from 'lucide-react'
import { coverage, sourceQA } from '@/lib/library'

const { day, total, last, published, pending, skipped, partial, unreviewed } = coverage

export function Coverage() {
  return (
    <details className="qa-coverage">
      <summary>
        <span>
          官方公示 <b>{total}</b> 条，本站收录 <b>{published}</b> 条
        </span>
        <span>
          另有 {pending.length} 条待补证、{skipped.length} 条已跳过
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
          <b>待补证</b>　需要核对图片、补全问题或确认条款适用条件，整条暂未收录。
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
  const message = pending.includes(number)
    ? '整题待补证，暂未收录到手册。'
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
