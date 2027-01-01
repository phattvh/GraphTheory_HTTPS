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
    title: 'Tô màu đồ thị DSatur và Welsh–Powell',
    to: '/docs/Architecture and algorithms',
    description:
      'Dựng đồ thị xung đột từ danh sách đăng ký thi, tự động phân ca không trùng sinh viên và so sánh kết quả giữa hai thuật toán.',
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
    title: 'Phân phòng FFD và xử lý tràn ca',
    to: '/docs/Architecture and algorithms',
    description:
      'Xếp môn vào phòng bằng thuật toán First-Fit Decreasing theo sĩ số, tự mở ca phụ khi vượt sức chứa và kiểm tra lại để tránh trùng lịch.',
    icon: (
      <svg className={styles.icon} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <rect x="3" y="4" width="7" height="7" rx="1" />
        <rect x="14" y="4" width="7" height="7" rx="1" />
        <rect x="3" y="14" width="18" height="6" rx="1" />
      </svg>
    ),
  },
  {
    title: 'Đồ thị xung đột với Cytoscape.js',
    to: '/docs/User guide',
    description:
      'Hiển thị môn thi theo màu ca, cạnh nối thể hiện số sinh viên thi chung, lọc nhanh theo từng ca và xem chi tiết từng nút.',
    icon: (
      <svg className={styles.icon} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <circle cx="12" cy="12" r="9" />
        <circle cx="12" cy="12" r="3" />
        <path d="M12 3v6M12 15v6M3 12h6M15 12h6" />
      </svg>
    ),
  },
  {
    title: 'Lịch thi khung 6h30 và cổng sinh viên',
    to: '/docs/User guide',
    description:
      'Xem lịch theo tuần (Thứ 2 đến Thứ 7, bắt đầu từ 6h30) trên FullCalendar. Sinh viên đăng nhập bằng MSSV hoặc email để xem lịch cá nhân.',
    icon: (
      <svg className={styles.icon} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <rect x="3" y="4" width="18" height="17" rx="2" />
        <path d="M8 2v4M16 2v4M3 10h18" />
      </svg>
    ),
  },
  {
    title: 'Nhập xuất Excel và in phiếu A4',
    to: '/docs/User guide',
    description:
      'Nạp danh sách từ CSV/Excel trong giao dịch ACID, xuất file Excel (.xlsx) font Times New Roman, CSV UTF-8 BOM và in phiếu dự thi A4.',
    icon: (
      <svg className={styles.icon} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" />
        <path d="M14 3v5h5M9 13h6M9 17h4" />
      </svg>
    ),
  },
  {
    title: 'Bảo mật HTTPS, JWT và nhật ký thao tác',
    to: '/docs/Security and authorization',
    description:
      'Caddy 2 tự cấp chứng chỉ TLS kèm header bảo mật, xác thực JWT + bcrypt theo vai trò, khóa sửa khi kỳ thi đã công bố và lưu audit log.',
    icon: (
      <svg className={styles.icon} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M12 3l8 3v5.5c0 4.6-3.3 8.4-8 9.5-4.7-1.1-8-4.9-8-9.5V6z" />
        <path d="M8.5 12l2.5 2.5 4.5-5" />
      </svg>
    ),
  },
];

const COMPONENTS = [
  ['Reverse proxy và HTTPS', 'Caddy 2 (TLS nội bộ / Let’s Encrypt, OWASP headers, Gzip, cache tài nguyên tĩnh)'],
  ['API backend', 'FastAPI, SQLAlchemy 2, Pydantic v2, Uvicorn, TTL cache trong bộ nhớ'],
  ['Cơ sở dữ liệu', 'PostgreSQL 16 (9 bảng, 12 chỉ mục, bảng audit_log, ON DELETE CASCADE)'],
  ['Thuật toán xếp lịch', 'DSatur, Welsh–Powell, First-Fit Decreasing (FFD), bộ kiểm tra xung đột'],
  ['Giao diện web', 'JavaScript thuần (tách mô-đun), Tailwind CSS v3 biên dịch sẵn, Cytoscape.js, FullCalendar, Chart.js'],
  ['Xuất báo cáo', 'OpenPyXL (.xlsx font Times New Roman), CSV UTF-8 BOM, mẫu in A4'],
  ['Kiểm thử và CI', '55 bộ kiểm thử (28 host + 27 backend), GitHub Actions CI và phát hành kèm SHA256SUMS'],
];

const NEWS = [
  { date: '02/01/2027', title: 'HTTPS 1.7.0 được phát hành', to: '/news/v1-7-0' },
  { date: '28/12/2026', title: 'HTTPS 1.6.1 được phát hành', to: '/news/v1-6-1' },
  { date: '19/12/2026', title: 'HTTPS 1.6.0 được phát hành', to: '/news/v1-6-0' },
  { date: '18/12/2026', title: 'HTTPS 1.5.1 được phát hành', to: '/news/v1-5-1' },
  { date: '16/12/2026', title: 'HTTPS 1.5.0 được phát hành', to: '/news/v1-5-0' },
  { date: '13/12/2026', title: 'HTTPS 1.4.0 được phát hành', to: '/news/v1-4-0' },
  { date: '13/12/2026', title: 'HTTPS 1.3.1 được phát hành', to: '/news/v1-3-1' },
  { date: '13/12/2026', title: 'HTTPS 1.3.0 được phát hành', to: '/news/v1-3-0' },
  { date: '12/12/2026', title: 'HTTPS 1.2.1 được phát hành', to: '/news/v1-2-1' },
  { date: '09/12/2026', title: 'HTTPS 1.2.0 được phát hành', to: '/news/v1-2-0' },
  { date: '09/12/2026', title: 'HTTPS 1.1.0 được phát hành', to: '/news/v1-1-0' },
  { date: '06/12/2026', title: 'HTTPS 1.0.0 được phát hành', to: '/news/v1-0-0' },
];

export default function Home() {
  const archImgUrl = useBaseUrl('/img/architecture.svg');

  return (
    <Layout
      title="Trang chủ"
      description="Hệ thống xếp lịch thi đại học tự động bằng lý thuyết đồ thị (DSatur, Welsh–Powell, FFD), triển khai bằng Docker qua HTTPS.">
      <main>
        <section className={styles.hero}>
          <div className={`container ${styles.heroGrid}`}>
            <div>
              <Link className={styles.badge} to="/news/v1-7-0">
                Phiên bản 1.7.0, phát hành ngày 02/01/2027
              </Link>
              <h1 className={styles.title}>
                Xếp lịch thi đại học tự động bằng lý thuyết đồ thị
              </h1>
              <p className={styles.lead}>
                HTTPS là hệ thống mã nguồn mở hỗ trợ xếp lịch thi tập trung cho phòng khảo thí: nạp danh sách đăng ký, dựng đồ thị xung đột, tô màu bằng DSatur hoặc Welsh–Powell, chia phòng theo FFD và công bố lịch cho sinh viên tra cứu qua HTTPS.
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
                Mở <code>https://localhost</code> và đăng nhập bằng <code>admin</code> / <code>admin123</code>. Xem chi tiết tại trang{' '}
                <Link to="/docs/Setup and deployment guide">Cài đặt và triển khai</Link>.
              </p>
            </div>
          </div>
        </section>

        <section className={styles.section}>
          <div className="container">
            <h2 className={styles.heading}>Chức năng chính</h2>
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
              Hệ thống chạy trên 3 container Docker tách biệt giữa reverse proxy, API xử lý và cơ sở dữ liệu.
            </p>
            <div className={styles.panel}>
              <img
                className={styles.diagram}
                src={archImgUrl}
                width="1280"
                height="680"
                decoding="async"
                alt="Sơ đồ kiến trúc hệ thống HTTPS"
              />
            </div>
            <p className={styles.caption}>
              Caddy 2 đảm nhiệm HTTPS và phục vụ file tĩnh. FastAPI và PostgreSQL 16 chỉ giao tiếp trong mạng nội bộ Docker. Xem thêm tại{' '}
              <Link to="/docs/Architecture and algorithms">Kiến trúc và thuật toán</Link>.
            </p>
          </div>
        </section>

        <section className={styles.section}>
          <div className="container">
            <h2 className={styles.heading}>Thành phần</h2>
            <p className={styles.subtitle}>
              Các thư viện và phần mềm mã nguồn mở dùng trong hệ thống.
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
