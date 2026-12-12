// SPDX-License-Identifier: Apache-2.0
import React from 'react';
import Link from '@docusaurus/Link';
import useBaseUrl from '@docusaurus/useBaseUrl';
import Layout from '@theme/Layout';
import CodeBlock from '@theme/CodeBlock';
import styles from './index.module.css';

const QUICKSTART_CMD = `git clone https://github.com/phattvh/GraphTheory_HTTPS.git
cd GraphTheory_HTTPS
cp .env.example .env
make up
make seed-demo`;

const FEATURES = [
  {
    title: 'Tô màu đồ thị DSatur & Welsh–Powell',
    to: '/docs/Architecture and algorithms',
    description:
      'Xây dựng đồ thị xung đột từ dữ liệu đăng ký thi, tự động phân ca không trùng sinh viên và đối chứng song song hai thuật toán.',
    icon: (
      <svg className={styles.icon} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <circle cx="6" cy="6" r="2.5" />
        <circle cx="18" cy="6" r="2.5" />
        <circle cx="12" cy="18" r="2.5" />
        <path d="M8.3 7.2 10.7 15.8M15.7 7.2 13.3 15.8M8.5 6h7" />
      </svg>
    ),
  },
  {
    title: 'Phân phòng FFD & Chống tràn ca thi',
    to: '/docs/Architecture and algorithms',
    description:
      'Thuật toán First-Fit Decreasing gom nhóm phòng tối ưu theo sĩ số, tự động mở ca phụ khi vượt tổng sức chứa và kiểm chứng 0% xung đột.',
    icon: (
      <svg className={styles.icon} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <rect x="3" y="4" width="7" height="7" rx="1" />
        <rect x="14" y="4" width="7" height="7" rx="1" />
        <rect x="3" y="14" width="18" height="6" rx="1" />
      </svg>
    ),
  },
  {
    title: 'Đồ thị xung đột Cytoscape.js',
    to: '/docs/User guide',
    description:
      'Trực quan hóa đỉnh môn thi tô màu theo ca, cạnh trọng số xung đột sinh viên, bảng chú giải trực quan và chi tiết từng môn thi.',
    icon: (
      <svg className={styles.icon} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <circle cx="12" cy="12" r="9" />
        <circle cx="12" cy="12" r="3" />
        <path d="M12 3v6M12 15v6M3 12h6M15 12h6" />
      </svg>
    ),
  },
  {
    title: 'Lịch thi khung 6h30 & Cổng Sinh viên',
    to: '/docs/User guide',
    description:
      'Lịch tuần Thứ 2–Thứ 7 chuẩn khung giờ 6h30 trên FullCalendar; sinh viên đăng nhập bằng MSSV hoặc Email để tra cứu lịch cá nhân.',
    icon: (
      <svg className={styles.icon} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <rect x="3" y="4" width="18" height="17" rx="2" />
        <path d="M8 2v4M16 2v4M3 10h18" />
      </svg>
    ),
  },
  {
    title: 'Import/Export Excel & In PDF A4',
    to: '/docs/User guide',
    description:
      'Nạp dữ liệu CSV/Excel theo giao dịch ACID, xuất lịch thi Excel (.xlsx) chuẩn font Times New Roman, CSV UTF-8 BOM và in Phiếu dự thi A4.',
    icon: (
      <svg className={styles.icon} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" />
        <path d="M14 3v5h5M9 13h6M9 17h4" />
      </svg>
    ),
  },
  {
    title: 'Bảo mật HTTPS, JWT RBAC & Audit Log',
    to: '/docs/Security and authorization',
    description:
      'Caddy 2 tự động cấp TLS kèm OWASP headers, xác thực JWT HS256 + bcrypt, phân quyền Admin/Sinh viên, khóa kỳ thi công bố và lưu Audit Log.',
    icon: (
      <svg className={styles.icon} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M12 3l8 3v5.5c0 4.6-3.3 8.4-8 9.5-4.7-1.1-8-4.9-8-9.5V6z" />
        <path d="M8.5 12l2.5 2.5 4.5-5" />
      </svg>
    ),
  },
];

const COMPONENTS = [
  ['Reverse Proxy & Auto-HTTPS', 'Caddy 2 (TLS nội bộ / Let’s Encrypt, OWASP headers, Gzip, HTTP caching)'],
  ['Backend API & Điều phối', 'FastAPI, SQLAlchemy 2, Pydantic v2, Uvicorn, In-memory TTL Cache'],
  ['Cơ sở dữ liệu', 'PostgreSQL 16 (9 bảng chuẩn hóa, 12 chỉ mục, Audit Log, ON DELETE CASCADE)'],
  ['Thuật toán Đồ thị & Phân phòng', 'DSatur, Welsh–Powell, First-Fit Decreasing (FFD), Verifier 0% xung đột'],
  ['Giao diện & Trực quan hóa', 'Vanilla JS (mô-đun hóa), Tailwind CSS v3 biên dịch sẵn, Cytoscape.js, FullCalendar, Chart.js'],
  ['Báo cáo & Trao đổi dữ liệu', 'OpenPyXL (.xlsx chuẩn Times New Roman), CSV UTF-8 BOM, In Phiếu dự thi PDF A4'],
  ['Kiểm thử & Tự động hóa', '54 bộ kiểm thử tự động (27 host + 27 backend), GitHub Actions CI & Release SHA256SUMS'],
];

const NEWS = [
  { date: '12/12/2026', title: 'GraphTheory_HTTPS 1.2.1 được phát hành', to: '/news/v1-2-1' },
  { date: '09/12/2026', title: 'GraphTheory_HTTPS 1.2.0 được phát hành', to: '/news/v1-2-0' },
  { date: '09/12/2026', title: 'GraphTheory_HTTPS 1.1.0 được phát hành', to: '/news/v1-1-0' },
  { date: '06/12/2026', title: 'GraphTheory_HTTPS 1.0.0 được phát hành', to: '/news/v1-0-0' },
];

export default function Home() {
  const archImgUrl = useBaseUrl('/img/architecture.svg');

  return (
    <Layout
      title="Trang chủ"
      description="Hệ thống Xếp lịch thi Đại học Tự động bằng Lý thuyết Đồ thị (DSatur, Welsh–Powell, FFD) triển khai qua Docker HTTPS.">
      <main>
        <section className={styles.hero}>
          <div className={`container ${styles.heroGrid}`}>
            <div>
              <Link className={styles.badge} to="/news/v1-2-1">
                Phiên bản 1.2.1 · Phát hành ngày 12/12/2026
              </Link>
              <h1 className={styles.title}>
                Xếp lịch thi Đại học Tự động bằng Lý thuyết Đồ thị
              </h1>
              <p className={styles.lead}>
                GraphTheory_HTTPS là hệ thống nguồn mở giúp Phòng Khảo thí tự động hóa toàn bộ quy trình xếp lịch thi: từ nạp danh sách đăng ký, dựng đồ thị xung đột, tô màu DSatur/Welsh–Powell, phân phòng FFD chống tràn ca cho đến công bố lịch thi trên Cổng Sinh viên qua HTTPS.
              </p>
              <div className={styles.actions}>
                <Link
                  className="button button--primary button--lg"
                  to="/docs/Setup and deployment guide">
                  Bắt đầu cài đặt
                </Link>
                <a
                  className="button button--outline button--primary button--lg"
                  href="https://github.com/phattvh/GraphTheory_HTTPS"
                  target="_blank"
                  rel="noopener noreferrer">
                  Mã nguồn trên GitHub
                </a>
              </div>
            </div>

            <div>
              <CodeBlock language="bash" title="Khởi chạy bằng Docker Compose">
                {QUICKSTART_CMD}
              </CodeBlock>
              <p className={styles.note}>
                Truy cập <code>https://localhost</code> (tài khoản mặc định <code>admin</code> / <code>admin123</code>). Chi tiết xem tại trang{' '}
                <Link to="/docs/Setup and deployment guide">Cài đặt & Triển khai</Link>.
              </p>
            </div>
          </div>
        </section>

        <section className={styles.section}>
          <div className="container">
            <h2 className={styles.heading}>Chức năng cốt lõi</h2>
            <div className={styles.features}>
              {FEATURES.map((item) => (
                <div key={item.title} className={styles.feature}>
                  {item.icon}
                  <h3>
                    <Link to={item.to}>{item.title}</Link>
                  </h3>
                  <p>{item.description}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        <section className={`${styles.section} ${styles.grey}`}>
          <div className="container">
            <h2 className={styles.heading}>Kiến trúc</h2>
            <p className={styles.subtitle}>
              Ba container Docker phối hợp tách biệt tầng TLS/Static, API xếp lịch và cơ sở dữ liệu quan hệ.
            </p>
            <div className={styles.panel}>
              <img
                className={styles.diagram}
                src={archImgUrl}
                width="960"
                height="390"
                decoding="async"
                alt="Sơ đồ kiến trúc hệ thống GraphTheory_HTTPS"
              />
            </div>
            <p className={styles.caption}>
              Caddy 2 đảm nhiệm chứng chỉ HTTPS tự động và phục vụ tài nguyên tĩnh biên dịch sẵn; FastAPI và PostgreSQL 16 chỉ giao tiếp trong mạng nội bộ Docker. Xem thêm tại{' '}
              <Link to="/docs/Architecture and algorithms">Kiến trúc & Thuật toán</Link>.
            </p>
          </div>
        </section>

        <section className={styles.section}>
          <div className="container">
            <h2 className={styles.heading}>Thành phần</h2>
            <p className={styles.subtitle}>
              Hệ thống được xây dựng hoàn toàn từ các phần mềm mã nguồn mở giấy phép OSI.
            </p>
            <div className={styles.tableFrame}>
              <table className={styles.table}>
                <thead>
                  <tr>
                    <th>Chức năng</th>
                    <th>Công nghệ</th>
                  </tr>
                </thead>
                <tbody>
                  {COMPONENTS.map(([role, tech]) => (
                    <tr key={role}>
                      <td>{role}</td>
                      <td>{tech}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </section>

        <section className={`${styles.section} ${styles.grey}`}>
          <div className="container">
            <h2 className={styles.heading}>Tin tức</h2>
            <ul className={styles.news}>
              {NEWS.map((post) => (
                <li key={post.to}>
                  <span className={styles.date}>{post.date}</span>
                  <Link to={post.to}>{post.title}</Link>
                </li>
              ))}
            </ul>
            <Link to="/news">Xem tất cả tin tức</Link>
          </div>
        </section>
      </main>
    </Layout>
  );
}
