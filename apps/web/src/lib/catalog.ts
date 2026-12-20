export const manuals = {
  RMUC: { slug: 'rmuc', title: '超级对抗赛' },
  RMUL: { slug: 'rmul', title: '高校联盟赛' },
  RMU: { slug: 'specs', title: '机器人制作规范' },
}
export type Code = keyof typeof manuals
export const codes = Object.keys(manuals) as Code[]
