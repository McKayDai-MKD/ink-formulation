import type { Schema, Struct } from '@strapi/strapi';

export interface HtmlFormulaLine extends Struct.ComponentSchema {
  collectionName: 'components_html_formula_lines';
  info: {
    displayName: 'formula_line';
  };
  attributes: {
    Material_Name: Schema.Attribute.String;
    Weight: Schema.Attribute.String;
  };
}

export interface HtmlFormulaLineList extends Struct.ComponentSchema {
  collectionName: 'components_html_formula_line_lists';
  info: {
    displayName: 'formula_line_list';
  };
  attributes: {
    lines: Schema.Attribute.Component<'html.formula-line', true>;
    Title: Schema.Attribute.String;
  };
}

export interface HtmlMinMax extends Struct.ComponentSchema {
  collectionName: 'components_html_min_maxes';
  info: {
    displayName: 'min-max';
  };
  attributes: {
    max: Schema.Attribute.Decimal;
    min: Schema.Attribute.Decimal;
  };
}

export interface RuleCompatibilityRule extends Struct.ComponentSchema {
  collectionName: 'components_rule_compatibility_rules';
  info: {
    displayName: 'compatibility-rule';
  };
  attributes: {
    base_tag: Schema.Attribute.Relation<'oneToOne', 'api::tag.tag'>;
    error_message: Schema.Attribute.String;
    ratio_type: Schema.Attribute.Enumeration<['min', 'max', 'exact']>;
    ratio_value: Schema.Attribute.Decimal;
    rule_name: Schema.Attribute.String;
    target_tag: Schema.Attribute.Relation<'oneToOne', 'api::tag.tag'>;
    unit: Schema.Attribute.Enumeration<['wt%', 'vol%']>;
  };
}

export interface RuleConditionalRule extends Struct.ComponentSchema {
  collectionName: 'components_rule_conditional_rules';
  info: {
    displayName: 'conditional-rule';
  };
  attributes: {
    banned_tags: Schema.Attribute.Relation<'oneToMany', 'api::tag.tag'>;
    error_message: Schema.Attribute.String;
    required_tags: Schema.Attribute.Relation<'oneToMany', 'api::tag.tag'>;
    rule_name: Schema.Attribute.String;
  };
}

export interface RuleDefaultRule extends Struct.ComponentSchema {
  collectionName: 'components_rule_default_rules';
  info: {
    displayName: 'default-rule';
  };
  attributes: {
    error_message: Schema.Attribute.String;
    max_untagged_ratio: Schema.Attribute.Decimal;
    rule_name: Schema.Attribute.String;
    untagged_handling: Schema.Attribute.Enumeration<['allow', 'restrict']>;
  };
}

export interface RuleDependencyRule extends Struct.ComponentSchema {
  collectionName: 'components_rule_dependency_rules';
  info: {
    displayName: 'dependency-rule';
  };
  attributes: {
    error_message: Schema.Attribute.String;
    min_count: Schema.Attribute.Integer;
    required_tag: Schema.Attribute.Relation<'oneToOne', 'api::tag.tag'>;
    rule_name: Schema.Attribute.String;
    trigger_tag: Schema.Attribute.Relation<'oneToOne', 'api::tag.tag'>;
  };
}

export interface RuleMutualExclusionRule extends Struct.ComponentSchema {
  collectionName: 'components_rule_mutual_exclusion_rules';
  info: {
    displayName: 'mutual-exclusion-rule';
  };
  attributes: {
    conflict_tags: Schema.Attribute.Relation<'oneToMany', 'api::tag.tag'>;
    error_message: Schema.Attribute.String;
    rule_name: Schema.Attribute.String;
  };
}

export interface RuleQuantityRule extends Struct.ComponentSchema {
  collectionName: 'components_rule_quantity_rules';
  info: {
    displayName: 'quantity-rule';
  };
  attributes: {
    constraint_type: Schema.Attribute.Enumeration<['count', 'usage']>;
    error_message: Schema.Attribute.String;
    max_value: Schema.Attribute.Decimal;
    min_value: Schema.Attribute.Decimal;
    rule_name: Schema.Attribute.String;
    target_tag: Schema.Attribute.Relation<'oneToOne', 'api::tag.tag'>;
  };
}

declare module '@strapi/strapi' {
  export module Public {
    export interface ComponentSchemas {
      'html.formula-line': HtmlFormulaLine;
      'html.formula-line-list': HtmlFormulaLineList;
      'html.min-max': HtmlMinMax;
      'rule.compatibility-rule': RuleCompatibilityRule;
      'rule.conditional-rule': RuleConditionalRule;
      'rule.default-rule': RuleDefaultRule;
      'rule.dependency-rule': RuleDependencyRule;
      'rule.mutual-exclusion-rule': RuleMutualExclusionRule;
      'rule.quantity-rule': RuleQuantityRule;
    }
  }
}
