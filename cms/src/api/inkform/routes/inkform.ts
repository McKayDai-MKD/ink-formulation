export default {
  routes: [
    {
      method: 'POST',
      path: '/inkform/validate',
      handler: 'inkform.validate',
      // 路由自己不带 type：Strapi 的 users-permissions 策略就匹配不到，
      // 会在进控制器之前直接 401「Missing or invalid credentials」。
      // 鉴权在控制器里自己做（管理后台会话）。
      config: { policies: [], middlewares: [], auth: false },
    },
    {
      method: 'POST',
      path: '/inkform/clarify',
      handler: 'inkform.clarify',
      config: { policies: [], middlewares: [], auth: false },
    },
    {
      method: 'POST',
      path: '/inkform/solve',
      handler: 'inkform.solve',
      config: { policies: [], middlewares: [], auth: false },
    },
    {
      method: 'POST',
      path: '/inkform/publish',
      handler: 'inkform.publish',
      config: { policies: [], middlewares: [], auth: false },
    },
    {
      method: 'GET',
      path: '/inkform/health',
      handler: 'inkform.health',
      config: { policies: [], middlewares: [], auth: false },
    },
    {
      method: 'GET',
      path: '/inkform/materials',
      handler: 'inkform.materials',
      config: { policies: [], middlewares: [], auth: false },
    },
    {
      method: 'GET',
      path: '/inkform/evidence/:sha',
      handler: 'inkform.evidence',
      config: { policies: [], middlewares: [], auth: false },
    },
    {
      method: 'GET',
      path: '/inkform/versions/:fid',
      handler: 'inkform.versions',
      config: { policies: [], middlewares: [], auth: false },
    },
    {
      method: 'GET',
      path: '/inkform/formulas',
      handler: 'inkform.formulas',
      config: { policies: [], middlewares: [], auth: false },
    },
    {
      method: 'GET',
      path: '/inkform/imports',
      handler: 'inkform.imports',
      config: { policies: [], middlewares: [], auth: false },
    },
    {
      method: 'POST',
      path: '/inkform/imports/stage',
      handler: 'inkform.importStage',
      config: { policies: [], middlewares: [], auth: false },
    },
    {
      method: 'POST',
      path: '/inkform/imports/confirm',
      handler: 'inkform.importConfirm',
      config: { policies: [], middlewares: [], auth: false },
    },
    {
      method: 'GET',
      path: '/inkform/whitelist',
      handler: 'inkform.whitelist',
      config: { policies: [], middlewares: [], auth: false },
    },
    {
      method: 'POST',
      path: '/inkform/whitelist',
      handler: 'inkform.whitelistAdd',
      config: { policies: [], middlewares: [], auth: false },
    },
    {
      method: 'POST',
      path: '/inkform/whitelist/remove',
      handler: 'inkform.whitelistRemove',
      config: { policies: [], middlewares: [], auth: false },
    },
    {
      method: 'GET',
      path: '/inkform/runs',
      handler: 'inkform.runs',
      config: { policies: [], middlewares: [], auth: false },
    },
    {
      method: 'GET',
      path: '/inkform/roles',
      handler: 'inkform.roles',
      config: { policies: [], middlewares: [], auth: false },
    },
    {
      method: 'POST',
      path: '/inkform/materials/sync',
      handler: 'inkform.materialsSync',
      config: { policies: [], middlewares: [], auth: false },
    },
  ],
};
