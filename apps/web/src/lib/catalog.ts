export const manuals = {
  RMUC: { slug: 'rmuc', title: '超级对抗赛' },
  RMUL: { slug: 'rmul', title: '高校联盟赛' },
  RMU: { slug: 'specs', title: '机器人制作规范' },
  RMUP: { slug: 'protocol', title: '通信协议' },
  RMUCP: { slug: 'rmuc-participant', title: 'RMUC 参赛手册' },
  RMULP: { slug: 'rmul-participant', title: 'RMUL 参赛手册' },
  RMUCA: { slug: 'rmuc-assessment', title: 'RMUC 技术评审' },
  RMULA: { slug: 'rmul-assessment', title: 'RMUL 技术评审' },
}
export type Code = keyof typeof manuals
export const codes = Object.keys(manuals) as Code[]
