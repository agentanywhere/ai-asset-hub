import { render, screen, fireEvent } from '@testing-library/react';
import { TagInput } from '../TagInput';

describe('TagInput', () => {
  it('renders existing tags', () => {
    render(<TagInput value={['nlp', 'vision']} onChange={jest.fn()} />);
    expect(screen.getByText('nlp')).toBeInTheDocument();
    expect(screen.getByText('vision')).toBeInTheDocument();
  });

  it('adds a tag on Enter key', () => {
    const onChange = jest.fn();
    render(<TagInput value={[]} onChange={onChange} />);
    const input = screen.getByRole('textbox');
    fireEvent.change(input, { target: { value: 'healthcare' } });
    fireEvent.keyDown(input, { key: 'Enter' });
    expect(onChange).toHaveBeenCalledWith(['healthcare']);
  });

  it('adds a tag on comma key', () => {
    const onChange = jest.fn();
    render(<TagInput value={[]} onChange={onChange} />);
    const input = screen.getByRole('textbox');
    fireEvent.change(input, { target: { value: 'finance' } });
    fireEvent.keyDown(input, { key: ',' });
    expect(onChange).toHaveBeenCalledWith(['finance']);
  });

  it('does not add duplicate tags', () => {
    const onChange = jest.fn();
    render(<TagInput value={['nlp']} onChange={onChange} />);
    const input = screen.getByRole('textbox');
    fireEvent.change(input, { target: { value: 'nlp' } });
    fireEvent.keyDown(input, { key: 'Enter' });
    expect(onChange).not.toHaveBeenCalled();
  });

  it('removes a tag when remove button is clicked', () => {
    const onChange = jest.fn();
    render(<TagInput value={['nlp', 'vision']} onChange={onChange} />);
    fireEvent.click(screen.getByLabelText('Remove tag nlp'));
    expect(onChange).toHaveBeenCalledWith(['vision']);
  });

  it('removes last tag on Backspace when input is empty', () => {
    const onChange = jest.fn();
    render(<TagInput value={['nlp', 'vision']} onChange={onChange} />);
    const input = screen.getByRole('textbox');
    fireEvent.keyDown(input, { key: 'Backspace' });
    expect(onChange).toHaveBeenCalledWith(['nlp']);
  });

  it('lowercases tags', () => {
    const onChange = jest.fn();
    render(<TagInput value={[]} onChange={onChange} />);
    const input = screen.getByRole('textbox');
    fireEvent.change(input, { target: { value: 'PRODUCTION' } });
    fireEvent.keyDown(input, { key: 'Enter' });
    expect(onChange).toHaveBeenCalledWith(['production']);
  });
});
