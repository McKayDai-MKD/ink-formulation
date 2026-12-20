/**
 * formula-history controller
 *
 * Besides the core CRUD actions this adds one read helper:
 *   GET /api/formula-histories/:documentId/full
 * returns a record with the nested Formula_Solutions[].lines[] populated.
 *
 * Strapi 5 populates only one level by default (`populate=*` gives the solutions
 * with their Title but not the lines underneath), so a consumer that wants the
 * complete formula needs a deep populate. This action does that in one place.
 */

import { factories } from '@strapi/strapi';

export default factories.createCoreController('api::formula-history.formula-history', ({ strapi }) => ({
  async full(ctx) {
    const { documentId } = ctx.params || {};
    if (!documentId) {
      return ctx.badRequest('documentId is required');
    }

    const entry = await strapi.documents('api::formula-history.formula-history').findOne({
      documentId,
      populate: {
        Formula_Solutions: {
          populate: ['lines'],
        },
      },
    });

    if (!entry) {
      return ctx.notFound('formula-history not found');
    }

    ctx.body = { data: entry };
  },
}));
