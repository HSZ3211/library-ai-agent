package com.example.library.vo;

import com.example.library.entity.Book;
import com.example.library.entity.BookCopy;
import lombok.Data;

import java.util.List;

@Data
public class BookDetailVO {
    private Book book;
    private List<BookCopy> copies;
}
