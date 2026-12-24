/**
 * formula-history custom routes
 *
 * Core CRUD routes live in formula-history.ts (createCoreRouter). This file adds
 * the one custom read route that returns the nested Formula_Solutions[].lines[].
 * Named with the 01- prefix so it loads before the core router (Strapi loads
 * route files alphabetically).
 */

export default {
  routes: [
    {
      method: 'GET',
      path: '/formula-histories/:documentId/full',
      handler: 'api::formula-history.formula-history.full',
      config: {},
    },
    {
      method: 'POST',
      path: '/formula-histories/:documentId/publish',
      handler: 'api::formula-history.formula-history.publish',
      config: {},
    },
  ],
};
