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
        { type: 'doc', id: 'README', label: 'Mục lục' },
        { type: 'doc', id: 'Setup and deployment guide', label: 'Cài đặt và triển khai' },
        { type: 'doc', id: 'User guide', label: 'Hướng dẫn sử dụng' },
      ],
    },
    {
      type: 'category',
      label: 'Thiết kế và thuật toán',
      items: [
        { type: 'doc', id: 'Product features', label: 'Tính năng sản phẩm' },
        { type: 'doc', id: 'Use case diagram', label: 'Sơ đồ Use Case' },
        { type: 'doc', id: 'Architecture and algorithms', label: 'Kiến trúc và thuật toán' },
        { type: 'doc', id: 'Database design', label: 'Thiết kế cơ sở dữ liệu' },
        { type: 'doc', id: 'Flow diagrams', label: 'Lưu đồ nghiệp vụ' },
        { type: 'doc', id: 'Security and authorization', label: 'Bảo mật và phân quyền' },
      ],
    },
    {
      type: 'category',
      label: 'Kỹ thuật và lộ trình',
      items: [
        { type: 'doc', id: 'Technology stack', label: 'Công nghệ sử dụng' },
        { type: 'doc', id: 'Implementation plan', label: 'Kế hoạch triển khai' },
        { type: 'doc', id: 'Project structure', label: 'Cấu trúc thư mục' },
        { type: 'doc', id: 'roadmap', label: 'Lộ trình phát triển' },
      ],
    },
  ],
};

module.exports = sidebars;
