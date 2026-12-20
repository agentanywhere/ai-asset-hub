import { render, screen, fireEvent } from '@testing-library/react';
import { Pagination } from '../Pagination';

describe('Pagination', () => {
  it('renders nothing when total <= limit', () => {
    const { container } = render(
      <Pagination skip={0} limit={20} total={15} onPage={jest.fn()} />
    );
    expect(container.firstChild).toBeNull();
  });

  it('renders page buttons when total > limit', () => {
    render(<Pagination skip={0} limit={10} total={30} onPage={jest.fn()} />);
    expect(screen.getByRole('navigation', { name: 'Pagination' })).toBeInTheDocument();
    expect(screen.getByLabelText('Page 1')).toBeInTheDocument();
    expect(screen.getByLabelText('Page 2')).toBeInTheDocument();
    expect(screen.getByLabelText('Page 3')).toBeInTheDocument();
  });

  it('marks current page with aria-current', () => {
    render(<Pagination skip={10} limit={10} total={30} onPage={jest.fn()} />);
    const page2 = screen.getByLabelText('Page 2');
    expect(page2).toHaveAttribute('aria-current', 'page');
  });

  it('disables Prev on first page', () => {
    render(<Pagination skip={0} limit={10} total={30} onPage={jest.fn()} />);
    expect(screen.getByLabelText('Previous page')).toBeDisabled();
    expect(screen.getByLabelText('Next page')).not.toBeDisabled();
  });

  it('disables Next on last page', () => {
    render(<Pagination skip={20} limit={10} total={30} onPage={jest.fn()} />);
    expect(screen.getByLabelText('Next page')).toBeDisabled();
  });

  it('calls onPage with correct skip when clicking page', () => {
    const onPage = jest.fn();
    render(<Pagination skip={0} limit={10} total={30} onPage={onPage} />);
    fireEvent.click(screen.getByLabelText('Page 3'));
    expect(onPage).toHaveBeenCalledWith(20);
  });

  it('calls onPage with skip-limit when clicking Prev', () => {
    const onPage = jest.fn();
    render(<Pagination skip={10} limit={10} total={30} onPage={onPage} />);
    fireEvent.click(screen.getByLabelText('Previous page'));
    expect(onPage).toHaveBeenCalledWith(0);
  });

  it('shows item range summary', () => {
    render(<Pagination skip={0} limit={10} total={25} onPage={jest.fn()} />);
    expect(screen.getByText('1–10 of 25')).toBeInTheDocument();
  });
});
