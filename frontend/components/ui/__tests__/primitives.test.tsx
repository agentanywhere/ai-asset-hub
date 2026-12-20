import { render, screen, fireEvent } from '@testing-library/react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';
import { Table, TableHeader, TableBody, TableRow, TableHead, TableCell } from '@/components/ui/table';
import { Tabs, TabsList, TabsTrigger, TabsContent } from '@/components/ui/tabs';

describe('ui primitives', () => {
  it('Button renders variants, disabled, and click', () => {
    const onClick = jest.fn();
    const { rerender } = render(
      <Button variant="default" onClick={onClick}>
        Save
      </Button>,
    );
    const btn = screen.getByRole('button', { name: 'Save' });
    expect(btn).toHaveAttribute('data-variant', 'default');
    fireEvent.click(btn);
    expect(onClick).toHaveBeenCalled();

    rerender(
      <Button variant="outline" disabled>
        Save
      </Button>,
    );
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled();
  });

  it('Input renders, accepts value, and honours disabled', () => {
    const onChange = jest.fn();
    const { rerender } = render(
      <Input aria-label="Name" value="alpha" onChange={onChange} />,
    );
    const input = screen.getByRole('textbox', { name: 'Name' });
    expect(input).toHaveValue('alpha');
    fireEvent.change(input, { target: { value: 'beta' } });
    expect(onChange).toHaveBeenCalled();

    rerender(<Input aria-label="Name" disabled />);
    expect(screen.getByRole('textbox', { name: 'Name' })).toBeDisabled();
  });

  it('Badge renders accent and default variants', () => {
    const { rerender } = render(<Badge variant="accent">active</Badge>);
    expect(screen.getByText('active')).toBeInTheDocument();
    rerender(<Badge variant="default">ok</Badge>);
    expect(screen.getByText('ok')).toBeInTheDocument();
  });

  it('Card renders title and content', () => {
    render(
      <Card>
        <CardHeader>
          <CardTitle>Profile</CardTitle>
        </CardHeader>
        <CardContent>Body</CardContent>
      </Card>,
    );
    expect(screen.getByText('Profile')).toBeInTheDocument();
    expect(screen.getByText('Body')).toBeInTheDocument();
  });

  it('Table renders headers and cells', () => {
    render(
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Version</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          <TableRow>
            <TableCell>1.0</TableCell>
          </TableRow>
        </TableBody>
      </Table>,
    );
    expect(screen.getByRole('columnheader', { name: 'Version' })).toBeInTheDocument();
    expect(screen.getByRole('cell', { name: '1.0' })).toBeInTheDocument();
  });

  it('Tabs switches panels', () => {
    render(
      <Tabs defaultValue="a">
        <TabsList>
          <TabsTrigger value="a">One</TabsTrigger>
          <TabsTrigger value="b">Two</TabsTrigger>
        </TabsList>
        <TabsContent value="a">Panel A</TabsContent>
        <TabsContent value="b">Panel B</TabsContent>
      </Tabs>,
    );
    expect(screen.getByText('Panel A')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('tab', { name: 'Two' }));
    expect(screen.getByText('Panel B')).toBeInTheDocument();
  });
});
