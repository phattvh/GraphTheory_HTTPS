// SPDX-License-Identifier: Apache-2.0
/**
 * @type {import('@docusaurus/plugin-content-docs').SidebarsConfig}
 */
const sidebars = {
  docsSidebar: [
    {
      type: 'category',
      label: 'Bắt đầu',
      items: [
        'README',
        'Setup and deployment guide',
        'User guide',
      ],
    },
    {
      type: 'category',
      label: 'Thiết kế & Thuật toán',
      items: [
        'Product features',
        'Use case diagram',
        'Architecture and algorithms',
        'Database design',
        'Flow diagrams',
        'Security and authorization',
      ],
    },
    {
      type: 'category',
      label: 'Kỹ thuật & Lộ trình',
      items: [
        'Technology stack',
        'Implementation plan',
        'Project structure',
        'roadmap',
      ],
    },
  ],
};

module.exports = sidebars;
