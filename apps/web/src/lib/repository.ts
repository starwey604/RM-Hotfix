export const repository = 'https://github.com/starwey604/RM-Hotfix'
export const coverageGuide = repository + '/blob/main/README.md#收录说明'
export const contributionGuide = repository + '/blob/main/CONTRIBUTING.md'

export function reviewProposal(season: number, number: number) {
  const params = new URLSearchParams({
    filename: 'contributions/' + season + '/qa-' + number + '.md',
    value: [
      '# ' + season + ' 赛季答疑 #' + number + ' 核实建议',
      '',
      '- 赛项与适用条件',
      '- 官方来源、手册版本、页码或条号',
      '- 可核对的原文或图号',
      '- 建议结论与仍需确认的问题',
      '',
    ].join('\n'),
  })
  return repository + '/new/main?' + params
}
