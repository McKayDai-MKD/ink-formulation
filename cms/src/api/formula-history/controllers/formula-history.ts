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

  /**
   * POST /api/formula-histories/:documentId/publish
   *
   * The publish gate: only a record whose verdict is `pass` may move to
   * `published`. Refuses advisory / warn / reject. The reason is returned so
   * the caller knows why — never a silent success.
   */
  async publish(ctx) {
    const { documentId } = ctx.params || {};
    if (!documentId) {
      return ctx.badRequest('documentId is required');
    }
    const service = strapi.documents('api::formula-history.formula-history');
    const entry = await service.findOne({ documentId });
    if (!entry) {
      return ctx.notFound('formula-history not found');
    }

    const verdict = String((entry as any).Verdict || '').toLowerCase();
    const reasons: Record<string, string> = {
      advisory: 'advisory: not trustworthy enough to publish (D0 / low coverage)',
      warn: 'warn: requires a human approval step, not a silent publish',
      reject: 'reject: blocked by a rule',
    };
    if (verdict !== 'pass') {
      ctx.status = 422;
      ctx.body = {
        data: null,
        error: {
          ok: false,
          verdict: verdict || 'missing',
          reason: reasons[verdict] || 'no verdict: nothing to publish',
        },
      };
      return;
    }

    const updated = await service.update({
      documentId,
      data: { State: 'published' } as any,
    });
    ctx.body = { data: { ...updated, State: 'published' } };
  },
}));
