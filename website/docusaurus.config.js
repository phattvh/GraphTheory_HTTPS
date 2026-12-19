// SPDX-License-Identifier: Apache-2.0
const { themes } = require('prism-react-renderer');
const lightCodeTheme = themes.github;
const darkCodeTheme = themes.dracula;

async function createConfig() {
  const remarkMath = (await import('remark-math')).default;
  const rehypeKatex = (await import('rehype-katex')).default;

  return {
    title: 'HTTPS',
    tagline: 'Hệ thống xếp lịch thi đại học tự động bằng lý thuyết đồ thị',
    favicon: 'img/logo.svg',
    url: 'https://https.runs-on.dev',
    baseUrl: '/',
    trailingSlash: false,
    organizationName: 'phattvh',
    projectName: 'GraphTheory_HTTPS',
    onBrokenLinks: 'warn',
    headTags: [
      {
        tagName: 'link',
        attributes: {
          rel: 'preconnect',
          href: 'https://cdn.jsdelivr.net',
          crossorigin: 'anonymous',
        },
      },
      {
        tagName: 'link',
        attributes: {
          rel: 'preload',
          as: 'image',
          href: '/img/architecture.svg',
        },
      },
    ],
    i18n: {
      defaultLocale: 'vi',
      locales: ['vi'],
    },
    markdown: {
      mermaid: true,
      hooks: {
        onBrokenMarkdownLinks: 'warn',
      },
    },
    themes: [
      '@docusaurus/theme-mermaid',
      [
        '@easyops-cn/docusaurus-search-local',
        {
          hashed: true,
          language: ['vi', 'en'],
          docsRouteBasePath: '/docs',
          blogRouteBasePath: '/news',
          docsDir: '../docs',
          blogDir: 'news',
          indexBlog: true,
        },
      ],
    ],
    stylesheets: [
      {
        href: 'https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css',
        type: 'text/css',
        integrity: 'sha384-nB0miv6/jRmo5UMMR1wu3Gz6NLsoTkbqJghGIsx//Rlm+ZU03BU6SQNC66uf4l5+',
        crossOrigin: 'anonymous',
      },
    ],
    presets: [
      [
        'classic',
        {
          docs: {
            path: '../docs',
            routeBasePath: 'docs',
            sidebarPath: require.resolve('./sidebars.js'),
            remarkPlugins: [remarkMath],
            rehypePlugins: [[rehypeKatex, { strict: false }]],
            editUrl: 'https://github.com/phattvh/GraphTheory_HTTPS/tree/main/',
          },
          blog: {
            path: './news',
            routeBasePath: 'news',
            showReadingTime: false,
            blogTitle: 'Tin tức phát hành',
            blogDescription: 'Cập nhật phiên bản mới của hệ thống xếp lịch thi HTTPS',
            blogSidebarTitle: 'Tất cả bản phát hành',
            blogSidebarCount: 'ALL',
            postsPerPage: 10,
            onInlineAuthors: 'ignore',
            onUntruncatedBlogPosts: 'ignore',
          },
          theme: {
            customCss: require.resolve('./src/css/custom.css'),
          },
        },
      ],
    ],
    themeConfig: {
      docs: {
        sidebar: {
          hideable: true,
          autoCollapseCategories: true,
        },
      },
      colorMode: {
        defaultMode: 'light',
        respectPrefersColorScheme: false,
      },
      navbar: {
        title: 'HTTPS',
        logo: {
          alt: 'HTTPS',
          src: 'img/logo.svg',
        },
        items: [
          {
            type: 'docSidebar',
            sidebarId: 'docsSidebar',
            position: 'left',
            label: 'Tài liệu',
          },
          {
            to: '/news',
            label: 'Tin tức',
            position: 'left',
          },
          {
            to: '/news/v1-6-0',
            label: 'Phiên bản 1.6.0',
            position: 'right',
          },
          {
            href: 'https://github.com/phattvh/GraphTheory_HTTPS',
            label: 'GitHub',
            position: 'right',
          },
        ],
      },
      footer: {
        style: 'light',
        links: [
          {
            title: 'Tài liệu',
            items: [
              {
                label: 'Cài đặt & Triển khai',
                to: '/docs/Setup and deployment guide',
              },
              {
                label: 'Hướng dẫn sử dụng',
                to: '/docs/User guide',
              },
              {
                label: 'Lộ trình',
                to: '/docs/roadmap',
              },
            ],
          },
          {
            title: 'Mã nguồn',
            items: [
              {
                label: 'GitHub',
                href: 'https://github.com/phattvh/GraphTheory_HTTPS',
              },
              {
                label: 'Releases',
                href: 'https://github.com/phattvh/GraphTheory_HTTPS/releases',
              },
              {
                label: 'Nhật ký thay đổi',
                href: 'https://github.com/phattvh/GraphTheory_HTTPS/blob/main/CHANGELOG.md',
              },
            ],
          },
          {
            title: 'Tham gia',
            items: [
              {
                label: 'Báo lỗi',
                href: 'https://github.com/phattvh/GraphTheory_HTTPS/issues/new/choose',
              },
              {
                label: 'Đóng góp mã nguồn',
                href: 'https://github.com/phattvh/GraphTheory_HTTPS/blob/main/CONTRIBUTING.md',
              },
              {
                label: 'Báo cáo lỗ hổng bảo mật',
                href: 'https://github.com/phattvh/GraphTheory_HTTPS/security/advisories/new',
              },
            ],
          },
        ],
        copyright: 'Bản quyền © 2026 Nhóm HTTPS. Phát hành theo giấy phép Apache-2.0.',
      },
      prism: {
        theme: lightCodeTheme,
        darkTheme: darkCodeTheme,
      },
    },
  };
}

module.exports = createConfig;
