/**
 * formula-history router
 *
 * Core CRUD routes plus one custom read route that returns the nested
 * Formula_Solutions[].lines[] (see the controller's `full` action).
 */

import { factories } from '@strapi/strapi';

export default factories.createCoreRouter('api::formula-history.formula-history');
