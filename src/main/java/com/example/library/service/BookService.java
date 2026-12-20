package com.example.library.service;

import com.example.library.common.BizException;
import com.example.library.common.ErrorCode;
import com.example.library.common.PageResult;
import com.example.library.dto.BookSaveDTO;
import com.example.library.dto.CopySaveDTO;
import com.example.library.entity.Book;
import com.example.library.entity.BookCopy;
import com.example.library.mapper.BookCopyMapper;
import com.example.library.mapper.BookMapper;
import com.example.library.vo.BookDetailVO;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;

@Service
@RequiredArgsConstructor
public class BookService {

    private final BookMapper bookMapper;
    private final BookCopyMapper copyMapper;

    public PageResult<Book> search(String keyword, String category, Boolean availableOnly, int page, int size) {
        page = Math.max(1, page);
        size = Math.min(Math.max(1, size), 100);
        int offset = (page - 1) * size;
        List<Book> list = bookMapper.search(trim(keyword), trim(category), availableOnly, offset, size);
        long total = bookMapper.countSearch(trim(keyword), trim(category), availableOnly);
        return new PageResult<>(list, total, page, size);
    }

    public BookDetailVO detail(Long id) {
        Book book = bookMapper.findById(id);
        if (book == null || book.getStatus() == null || book.getStatus() != 1) {
            throw new BizException(ErrorCode.NOT_FOUND, "图书不存在或已下架");
        }
        BookDetailVO vo = new BookDetailVO();
        vo.setBook(book);
        vo.setCopies(copyMapper.listByBook(id));
        return vo;
    }

    public List<String> categories() {
        return bookMapper.listCategories();
    }

    public PageResult<Book> adminSearch(String keyword, String category, Integer status, int page, int size) {
        page = Math.max(1, page);
        size = Math.min(Math.max(1, size), 100);
        int offset = (page - 1) * size;
        List<Book> list = bookMapper.adminSearch(trim(keyword), trim(category), status, offset, size);
        long total = bookMapper.countAdminSearch(trim(keyword), trim(category), status);
        return new PageResult<>(list, total, page, size);
    }

    @Transactional
    public Book save(BookSaveDTO dto) {
        Book book = new Book();
        book.setIsbn(trim(dto.getIsbn()));
        book.setTitle(dto.getTitle().trim());
        book.setAuthor(dto.getAuthor().trim());
        book.setPublisher(trim(dto.getPublisher()));
        book.setCategory(dto.getCategory().trim());
        book.setPublishYear(dto.getPublishYear());
        book.setPrice(dto.getPrice() == null ? java.math.BigDecimal.ZERO : dto.getPrice());
        book.setLocation(trim(dto.getLocation()));
        book.setSummary(dto.getSummary());
        book.setStatus(dto.getStatus() == null ? 1 : dto.getStatus());
        bookMapper.insert(book);
        return bookMapper.findById(book.getId());
    }

    @Transactional
    public void update(Long id, BookSaveDTO dto) {
        Book book = bookMapper.findById(id);
        if (book == null) {
            throw new BizException(ErrorCode.NOT_FOUND, "图书不存在");
        }
        book.setIsbn(trim(dto.getIsbn()));
        book.setTitle(dto.getTitle().trim());
        book.setAuthor(dto.getAuthor().trim());
        book.setPublisher(trim(dto.getPublisher()));
        book.setCategory(dto.getCategory().trim());
        book.setPublishYear(dto.getPublishYear());
        if (dto.getPrice() != null) {
            book.setPrice(dto.getPrice());
        }
        book.setLocation(trim(dto.getLocation()));
        book.setSummary(dto.getSummary());
        bookMapper.update(book);
    }

    public void updateStatus(Long id, int status) {
        if (bookMapper.updateStatus(id, status) == 0) {
            throw new BizException(ErrorCode.NOT_FOUND, "图书不存在");
        }
    }

    public List<BookCopy> copies(Long bookId) {
        return copyMapper.listByBook(bookId);
    }

    @Transactional
    public void addCopy(Long bookId, CopySaveDTO dto) {
        Book book = bookMapper.findById(bookId);
        if (book == null) {
            throw new BizException(ErrorCode.NOT_FOUND, "图书不存在");
        }
        BookCopy copy = new BookCopy();
        copy.setBookId(bookId);
        copy.setBarcode(dto.getBarcode().trim());
        copy.setLocation(trim(dto.getLocation()));
        copy.setStatus(0);
        copyMapper.insert(copy);
        bookMapper.increaseTotal(bookId);
    }

    @Transactional
    public void updateCopyStatus(Long copyId, int status) {
        BookCopy copy = copyMapper.findById(copyId);
        if (copy == null) {
            throw new BizException(ErrorCode.NOT_FOUND, "副本不存在");
        }
        if (copy.getStatus() == 1) {
            throw new BizException(ErrorCode.STATE_INVALID, "副本借出中，请先归还再调整状态");
        }
        if (status != 0 && status != 2) {
            throw new BizException(ErrorCode.BAD_REQUEST, "副本状态只能设为在馆或停用");
        }
        if (copy.getStatus() == 0 && status == 2) {
            if (bookMapper.decreaseAvailable(copy.getBookId()) != 1) {
                throw new BizException(ErrorCode.STATE_INVALID, "库存异常，无法停用副本");
            }
        } else if (copy.getStatus() == 2 && status == 0) {
            bookMapper.increaseAvailable(copy.getBookId());
        }
        copyMapper.update(copyId, status, copy.getLocation());
    }

    public Book findById(Long id) {
        Book book = bookMapper.findById(id);
        if (book == null) {
            throw new BizException(ErrorCode.NOT_FOUND, "图书不存在");
        }
        return book;
    }

    private String trim(String s) {
        return s == null ? null : s.trim();
    }
}
